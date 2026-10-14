import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ncap_p0.organization import (
    JointConsensusManager, MemberRecord, MembershipLedger, GovernancePolicy,
    PersistentGovernanceEngine, ReplicaIdentity, SQLiteGovernanceStore,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_fixture():
    identities = {name: ReplicaIdentity.generate(name) for name in "abcde"}
    old_members = {name: MemberRecord(name,"region-a",identities[name].public_key_bytes,identities[name].key_id) for name in "abcd"}
    old = GovernancePolicy("members",1,"0"*64,old_members,{"DEFAULT":2,"REGION_SPLIT":3,"MEMBERSHIP_CHANGE":3},NOW.isoformat().replace("+00:00","Z"))
    new_members = {name: old_members[name] for name in "abc"}
    new_members["e"] = MemberRecord("e","region-a",identities["e"].public_key_bytes,identities["e"].key_id,joined_version=2)
    new = GovernancePolicy("members",2,old.digest,new_members,{"DEFAULT":2,"REGION_SPLIT":3,"MEMBERSHIP_CHANGE":3},NOW.isoformat().replace("+00:00","Z"))
    trust = {name: identity.public_key_bytes for name,identity in identities.items()}
    return identities,old,new,trust


class PersistentGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"governance.db"
        self.connection=sqlite3.connect(self.path);self.connection.execute("PRAGMA foreign_keys=ON")
        self.store=SQLiteGovernanceStore(self.connection);self.ids,self.old,self.new,self.trust=make_fixture()

    def tearDown(self):
        try:self.connection.close()
        except Exception:pass
        self.tmp.cleanup()

    def test_action_votes_and_state_survive_restart(self):
        ledger=MembershipLedger(self.old);engine=PersistentGovernanceEngine(ledger,self.store,NOW)
        action=engine.propose("REGION_SPLIT",{"region":"a"},"a",NOW);engine.confirm(action.action_id,"b",NOW);engine.confirm(action.action_id,"c",NOW)
        self.connection.close();self.connection=sqlite3.connect(self.path);self.connection.execute("PRAGMA foreign_keys=ON")
        restored=PersistentGovernanceEngine(MembershipLedger(self.old),SQLiteGovernanceStore(self.connection),NOW)
        self.assertEqual(restored.actions[action.action_id].state,"CONFIRMED");self.assertEqual(restored.actions[action.action_id].confirmations,{"a","b","c"})

    def test_vote_and_audit_are_atomic(self):
        engine=PersistentGovernanceEngine(MembershipLedger(self.old),self.store,NOW);action=engine.propose("REGION_SPLIT",{},"a",NOW)
        before=self.connection.execute("SELECT COUNT(*) FROM governance_audit").fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):self.store.save_action_and_vote(action,"b","INVALID",NOW)
        self.assertEqual(before,self.connection.execute("SELECT COUNT(*) FROM governance_audit").fetchone()[0])


class JointConsensusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"joint.db"
        self.connection=sqlite3.connect(self.path);self.connection.execute("PRAGMA foreign_keys=ON")
        self.store=SQLiteGovernanceStore(self.connection);self.ids,self.old,self.new,self.trust=make_fixture()
        self.ledger=MembershipLedger(self.old);self.store.save_genesis(self.old,NOW)
        self.manager=JointConsensusManager(self.ledger,self.store,"organism-test",self.trust)

    def tearDown(self):
        try:self.connection.close()
        except Exception:pass
        self.tmp.cleanup()

    def propose(self,ttl=120):return self.manager.propose(self.new,"a",NOW,self.ids["a"],ttl)
    def vote(self,joint,member,electorate,when=NOW):return self.manager.submit_local_vote(joint.action.action_id,electorate,self.ids[member],when)

    def test_old_quorum_alone_cannot_commit(self):
        joint=self.propose();self.vote(joint,"b","OLD");self.vote(joint,"c","OLD");self.assertEqual(joint.action.state,"PENDING")
        with self.assertRaises(ValueError):self.manager.commit(joint.action.action_id,NOW)

    def test_new_quorum_alone_cannot_commit(self):
        joint=self.propose();self.vote(joint,"b","NEW");self.vote(joint,"e","NEW");self.assertEqual(joint.action.state,"PENDING")

    def test_both_quorums_commit_atomically(self):
        joint=self.propose();self.vote(joint,"b","OLD");self.vote(joint,"c","OLD");self.vote(joint,"b","NEW");self.vote(joint,"e","NEW")
        self.assertEqual(joint.action.state,"CONFIRMED");self.manager.commit(joint.action.action_id,NOW)
        rows=[tuple(r) for r in self.connection.execute("SELECT version,state FROM membership_policies ORDER BY version")]
        self.assertEqual(rows,[(1,"SUPERSEDED"),(2,"ACTIVE")])

    def test_pending_reconfiguration_restores_and_continues(self):
        joint=self.propose();self.vote(joint,"b","OLD")
        action_id=joint.action.action_id
        self.connection.close();self.connection=sqlite3.connect(self.path);self.connection.execute("PRAGMA foreign_keys=ON")
        store=SQLiteGovernanceStore(self.connection);manager=JointConsensusManager(self.ledger,store,"organism-test",self.trust)
        restored=manager.pending[action_id]
        self.assertEqual(restored.old_votes,{"a","b"});self.assertEqual(restored.new_votes,{"a"})
        self.assertIn(("OLD","b"),restored.signed_envelopes)
        manager.submit_local_vote(action_id,"OLD",self.ids["c"],NOW+timedelta(seconds=1))
        manager.submit_local_vote(action_id,"NEW",self.ids["b"],NOW+timedelta(seconds=1))
        manager.submit_local_vote(action_id,"NEW",self.ids["e"],NOW+timedelta(seconds=1))
        self.assertEqual(restored.action.state,"CONFIRMED");manager.commit(action_id,NOW+timedelta(seconds=1));self.assertEqual(self.ledger.current.version,2)

    def test_signed_vote_tampering_is_rejected(self):
        joint=self.propose();envelope=self.manager.create_vote_envelope(joint.action.action_id,"OLD",self.ids["b"],NOW)
        envelope["payload"]["electorate"]="NEW"
        with self.assertRaises(ValueError):self.manager.ingest_vote_envelope(envelope,NOW)

    def test_vote_for_other_policy_digest_is_rejected_even_when_resigned(self):
        joint=self.propose();envelope=self.manager.create_vote_envelope(joint.action.action_id,"OLD",self.ids["b"],NOW)
        envelope["payload"]["new_policy_digest"]="0"*64
        envelope=self.ids["b"].sign_envelope({k:v for k,v in envelope.items() if k!="auth"})
        with self.assertRaises(ValueError):self.manager.ingest_vote_envelope(envelope,NOW)

    def test_duplicate_signed_vote_is_idempotent(self):
        joint=self.propose();envelope=self.manager.create_vote_envelope(joint.action.action_id,"OLD",self.ids["b"],NOW)
        self.manager.ingest_vote_envelope(envelope,NOW);self.manager.ingest_vote_envelope(envelope,NOW)
        count=self.connection.execute("SELECT COUNT(*) FROM joint_signed_votes WHERE action_id=? AND member_id='b' AND electorate='OLD'",(joint.action.action_id,)).fetchone()[0]
        self.assertEqual(count,1)

    def test_expired_pending_is_restored_then_refuses_vote(self):
        joint=self.propose(ttl=1);action_id=joint.action.action_id
        self.connection.close();self.connection=sqlite3.connect(self.path);self.connection.execute("PRAGMA foreign_keys=ON")
        manager=JointConsensusManager(self.ledger,SQLiteGovernanceStore(self.connection),"organism-test",self.trust)
        late=NOW+timedelta(seconds=2);restored=manager.pending[action_id];restored.recompute(late)
        envelope=manager.create_vote_envelope(action_id,"OLD",self.ids["b"],NOW)
        manager.ingest_vote_envelope(envelope,late);self.assertEqual(restored.action.state,"EXPIRED")

    def test_unsigned_vote_api_is_disabled(self):
        joint=self.propose()
        with self.assertRaises(RuntimeError):self.manager.vote(joint.action.action_id,"b","OLD",NOW)

if __name__=="__main__":unittest.main()
