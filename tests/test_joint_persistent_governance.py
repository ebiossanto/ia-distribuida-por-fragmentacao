import sqlite3
import tempfile
import unittest
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ncap_p0.organization import (
    GovernedAction, JointConsensusManager, MemberRecord, MembershipLedger,
    GovernancePolicy, PersistentGovernanceEngine, ReplicaIdentity,
    SQLiteGovernanceStore,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def policy(version=1, previous="0"*64, member_names=("a","b","c","d"), identities=None):
    identities = identities or {name: ReplicaIdentity.generate(name) for name in member_names}
    members = {
        name: MemberRecord(name, "region-a", identities[name].public_key_bytes, identities[name].key_id)
        for name in member_names
    }
    return GovernancePolicy(
        "members", version, previous, members,
        {"DEFAULT": 2, "REGION_SPLIT": 3, "MEMBERSHIP_CHANGE": 3},
        NOW.isoformat().replace("+00:00", "Z"),
    )


class PersistentGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "governance.db"
        self.connection = sqlite3.connect(self.path)
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.store = SQLiteGovernanceStore(self.connection)
        self.genesis = policy()
        self.ledger = MembershipLedger(self.genesis)

    def tearDown(self):
        self.connection.close(); self.tmp.cleanup()

    def test_action_votes_and_state_survive_restart(self):
        engine = PersistentGovernanceEngine(self.ledger, self.store, NOW)
        action = engine.propose("REGION_SPLIT", {"region":"a"}, "a", NOW)
        engine.confirm(action.action_id, "b", NOW)
        engine.confirm(action.action_id, "c", NOW)
        self.assertEqual(action.state, "CONFIRMED")
        self.connection.close()
        self.connection = sqlite3.connect(self.path); self.connection.execute("PRAGMA foreign_keys=ON")
        reopened = SQLiteGovernanceStore(self.connection)
        restored = PersistentGovernanceEngine(MembershipLedger(self.genesis), reopened, NOW)
        self.assertEqual(restored.actions[action.action_id].state, "CONFIRMED")
        self.assertEqual(restored.actions[action.action_id].confirmations, {"a","b","c"})

    def test_vote_and_audit_are_atomic(self):
        engine = PersistentGovernanceEngine(self.ledger, self.store, NOW)
        action = engine.propose("REGION_SPLIT", {}, "a", NOW)
        before = self.connection.execute("SELECT COUNT(*) FROM governance_audit").fetchone()[0]
        original = self.store.connection
        # Duplicate with an invalid electorate must roll back action update and audit.
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.save_action_and_vote(action, "b", "INVALID", NOW)
        after = self.connection.execute("SELECT COUNT(*) FROM governance_audit").fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM governance_votes WHERE member_id='b'").fetchone()[0], 0)


class JointConsensusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name)/"joint.db"
        self.connection = sqlite3.connect(self.path); self.connection.execute("PRAGMA foreign_keys=ON")
        self.store = SQLiteGovernanceStore(self.connection)
        self.old = policy(); self.ledger = MembershipLedger(self.old); self.store.save_genesis(self.old, NOW)
        self.identities = {name: ReplicaIdentity.generate(name) for name in ("a","b","c","d","e")}
        # Preserve old keys for overlapping members and add e, remove d.
        new_members = {}
        for name in ("a","b","c"):
            old_member = self.old.members[name]
            new_members[name] = MemberRecord(name, old_member.region_id, old_member.public_key, old_member.key_id)
        new_members["e"] = MemberRecord("e", "region-a", self.identities["e"].public_key_bytes, self.identities["e"].key_id, joined_version=2)
        self.new = GovernancePolicy("members",2,self.old.digest,new_members,
                                    {"DEFAULT":2,"REGION_SPLIT":3,"MEMBERSHIP_CHANGE":3},
                                    NOW.isoformat().replace("+00:00","Z"))
        self.manager = JointConsensusManager(self.ledger, self.store)

    def tearDown(self): self.connection.close(); self.tmp.cleanup()

    def test_old_quorum_alone_cannot_commit(self):
        joint = self.manager.propose(self.new, "a", NOW)
        self.manager.vote(joint.action.action_id,"b","OLD",NOW)
        self.manager.vote(joint.action.action_id,"c","OLD",NOW)
        self.assertEqual(joint.action.state,"PENDING")
        with self.assertRaises(ValueError): self.manager.commit(joint.action.action_id,NOW)

    def test_new_quorum_alone_cannot_commit(self):
        joint = self.manager.propose(self.new,"a",NOW)
        self.manager.vote(joint.action.action_id,"b","NEW",NOW)
        self.manager.vote(joint.action.action_id,"e","NEW",NOW)
        self.assertEqual(joint.action.state,"PENDING")

    def test_both_quorums_commit_atomically(self):
        joint=self.manager.propose(self.new,"a",NOW)
        for member in ("b","c"): self.manager.vote(joint.action.action_id,member,"OLD",NOW)
        for member in ("b","e"): self.manager.vote(joint.action.action_id,member,"NEW",NOW)
        self.assertEqual(joint.action.state,"CONFIRMED")
        committed=self.manager.commit(joint.action.action_id,NOW)
        self.assertEqual(committed.version,2);self.assertEqual(self.ledger.current.version,2)
        rows=[tuple(row) for row in self.connection.execute("SELECT version,state FROM membership_policies ORDER BY version").fetchall()]
        self.assertEqual(rows,[(1,"SUPERSEDED"),(2,"ACTIVE")])

    def test_partition_during_joint_vote_then_heal(self):
        joint=self.manager.propose(self.new,"a",NOW)
        # Old side reaches quorum, new side is partitioned without e.
        for member in ("b","c"): self.manager.vote(joint.action.action_id,member,"OLD",NOW)
        self.manager.vote(joint.action.action_id,"b","NEW",NOW)
        self.assertEqual(joint.action.state,"PENDING")
        # Healing permits e to contribute to the new electorate.
        self.manager.vote(joint.action.action_id,"e","NEW",NOW+timedelta(seconds=1))
        self.assertEqual(joint.action.state,"CONFIRMED")
        self.manager.commit(joint.action.action_id,NOW+timedelta(seconds=1))

    def test_expired_joint_change_cannot_commit(self):
        joint=self.manager.propose(self.new,"a",NOW,ttl_seconds=1)
        late=NOW+timedelta(seconds=2)
        self.manager.vote(joint.action.action_id,"b","OLD",late)
        self.assertEqual(joint.action.state,"EXPIRED")
        with self.assertRaises(ValueError): self.manager.commit(joint.action.action_id,late)

    def test_failed_commit_rolls_back_policy_transition(self):
        joint=self.manager.propose(self.new,"a",NOW)
        for m in ("b","c"): self.manager.vote(joint.action.action_id,m,"OLD",NOW)
        for m in ("b","e"): self.manager.vote(joint.action.action_id,m,"NEW",NOW)
        # Preinsert version 2 to force the transactional policy insert to fail.
        self.connection.execute("INSERT INTO membership_policies VALUES(2,'collision',?,'{}','CANDIDATE',?)",(self.old.digest,NOW.isoformat()))
        self.connection.commit()
        with self.assertRaises(sqlite3.IntegrityError): self.manager.commit(joint.action.action_id,NOW)
        state=self.connection.execute("SELECT state FROM membership_policies WHERE version=1").fetchone()[0]
        self.assertEqual(state,"ACTIVE")
        self.assertEqual(self.ledger.current.version,1)

if __name__=="__main__": unittest.main()
