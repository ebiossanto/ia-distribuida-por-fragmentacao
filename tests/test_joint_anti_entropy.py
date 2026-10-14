import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ncap_p0.organization import (
    JointAntiEntropy, JointConsensusManager, MemberRecord, MembershipLedger,
    GovernancePolicy, ReplicaIdentity, SQLiteGovernanceStore,
)

NOW=datetime(2026,1,1,tzinfo=timezone.utc)


def fixture():
    ids={x:ReplicaIdentity.generate(x) for x in "abcde"}
    old_members={x:MemberRecord(x,"region-a",ids[x].public_key_bytes,ids[x].key_id) for x in "abcd"}
    old=GovernancePolicy("members",1,"0"*64,old_members,{"DEFAULT":2,"MEMBERSHIP_CHANGE":3},NOW.isoformat().replace("+00:00","Z"))
    new_members={x:old_members[x] for x in "abc"}
    new_members["e"]=MemberRecord("e","region-a",ids["e"].public_key_bytes,ids["e"].key_id,joined_version=2)
    new=GovernancePolicy("members",2,old.digest,new_members,{"DEFAULT":2,"MEMBERSHIP_CHANGE":3},NOW.isoformat().replace("+00:00","Z"))
    trust={x:i.public_key_bytes for x,i in ids.items()}
    return ids,old,new,trust


class JointAntiEntropyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.ids,self.old,self.new,self.trust=fixture()
        self.path_a=self.root/"a.db";self.path_b=self.root/"b.db"
        conn=sqlite3.connect(self.path_a);conn.execute("PRAGMA foreign_keys=ON")
        store=SQLiteGovernanceStore(conn);store.save_genesis(self.old,NOW)
        ledger=MembershipLedger(self.old);manager=JointConsensusManager(ledger,store,"organism-test",self.trust)
        joint=manager.propose(self.new,"a",NOW,self.ids["a"]);self.action_id=joint.action.action_id
        conn.close();shutil.copy2(self.path_a,self.path_b)
        self.left=self.open(self.path_a);self.right=self.open(self.path_b)

    def open(self,path):
        conn=sqlite3.connect(path);conn.execute("PRAGMA foreign_keys=ON")
        store=SQLiteGovernanceStore(conn);manager=JointConsensusManager(MembershipLedger(self.old),store,"organism-test",self.trust)
        manager._test_connection=conn
        return manager

    def tearDown(self):
        self.left._test_connection.close();self.right._test_connection.close();self.tmp.cleanup()

    def test_exchanges_only_missing_message_ids(self):
        self.left.submit_local_vote(self.action_id,"OLD",self.ids["b"],NOW)
        self.right.submit_local_vote(self.action_id,"NEW",self.ids["b"],NOW)
        plans=JointAntiEntropy.compare(self.left,self.right);self.assertEqual(len(plans),1)
        self.assertEqual(len(plans[0].missing_locally),1);self.assertEqual(len(plans[0].missing_remotely),1)
        result=JointAntiEntropy.synchronize(self.left,self.right,NOW+timedelta(seconds=1))
        self.assertEqual(result.imported_left,1);self.assertEqual(result.imported_right,1)
        left_ids=self.left.store.joint_vote_message_ids(self.action_id);right_ids=self.right.store.joint_vote_message_ids(self.action_id)
        self.assertEqual(left_ids,right_ids)

    def test_second_sync_transfers_nothing(self):
        self.left.submit_local_vote(self.action_id,"OLD",self.ids["b"],NOW)
        JointAntiEntropy.synchronize(self.left,self.right,NOW+timedelta(seconds=1))
        result=JointAntiEntropy.synchronize(self.left,self.right,NOW+timedelta(seconds=2))
        self.assertEqual((result.imported_left,result.imported_right),(0,0))

    def test_candidate_divergence_detected_before_import(self):
        self.right.pending[self.action_id].new_policy.digest="f"*64
        result=JointAntiEntropy.synchronize(self.left,self.right,NOW)
        self.assertEqual(len(result.conflicts),1)
        self.assertEqual(result.conflicts[0].conflict_reason,"candidate policy divergence")
        self.assertEqual((result.imported_left,result.imported_right),(0,0))

    def test_unknown_action_is_not_merged_implicitly(self):
        other_new=GovernancePolicy("members",2,self.old.digest,self.new.members,{"DEFAULT":2,"MEMBERSHIP_CHANGE":2},NOW.isoformat().replace("+00:00","Z"))
        self.left.propose(other_new,"a",NOW,self.ids["a"])
        plans=JointAntiEntropy.compare(self.left,self.right)
        self.assertEqual([p.action_id for p in plans],[self.action_id])

    def test_sync_can_complete_both_quorums(self):
        for member in ("b","c"):self.left.submit_local_vote(self.action_id,"OLD",self.ids[member],NOW)
        for member in ("b","e"):self.right.submit_local_vote(self.action_id,"NEW",self.ids[member],NOW)
        JointAntiEntropy.synchronize(self.left,self.right,NOW+timedelta(seconds=1))
        self.assertEqual(self.left.pending[self.action_id].action.state,"CONFIRMED")
        self.assertEqual(self.right.pending[self.action_id].action.state,"CONFIRMED")

if __name__=="__main__":unittest.main()
