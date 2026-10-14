import unittest
from datetime import datetime,timedelta,timezone
from ncap_p0.organization import ReplicaIdentity,MemberRecord,GovernancePolicy,MembershipLedger,GovernanceEngine,PartitionedVotingNetwork
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def setup_engine(quorums=None):
 ids=[ReplicaIdentity.generate(f"m{i}") for i in range(4)]
 members={i.replica_id:MemberRecord(i.replica_id,f"region-{n%2}",i.public_key_bytes,i.key_id) for n,i in enumerate(ids)}
 q={"DEFAULT":2,"REGION_SPLIT":3,"REGION_MERGE":3,"SUBSTITUTION_CREATED":2,"MEMBERSHIP_CHANGE":3,"KEY_ROTATION":3,"KEY_REVOCATION":3};q.update(quorums or {})
 policy=GovernancePolicy("members",1,"0"*64,members,q,NOW.isoformat().replace('+00:00','Z'))
 ledger=MembershipLedger(policy);return ids,ledger,GovernanceEngine(ledger)
class GovernanceTests(unittest.TestCase):
 def test_event_specific_quorum(self):
  ids,l,e=setup_engine();a=e.propose("REGION_SPLIT",{},"m0",NOW);self.assertEqual(a.required_quorum,3);b=e.propose("SUBSTITUTION_CREATED",{},"m0",NOW);self.assertEqual(b.required_quorum,2)
 def test_lifecycle_confirm_reject_expire(self):
  ids,l,e=setup_engine();a=e.propose("REGION_SPLIT",{},"m0",NOW,2);e.confirm(a.action_id,"m1",NOW);e.confirm(a.action_id,"m2",NOW);self.assertEqual(a.state,"CONFIRMED")
  b=e.propose("REGION_MERGE",{},"m0",NOW);e.reject(b.action_id,"unsafe",NOW);self.assertEqual(b.state,"REJECTED")
  c=e.propose("MEMBERSHIP_CHANGE",{},"m0",NOW,1);e.confirm(c.action_id,"m1",NOW+timedelta(seconds=2));self.assertEqual(c.state,"EXPIRED")
 def test_guarded_action_not_applied_before_confirmation(self):
  ids,l,e=setup_engine();a=e.propose("REGION_MERGE",{"x":1},"m0",NOW)
  with self.assertRaises(ValueError):e.apply_once(a.action_id,lambda p:p)
  e.confirm(a.action_id,"m1",NOW);e.confirm(a.action_id,"m2",NOW);self.assertEqual(e.apply_once(a.action_id,lambda p:p["x"]),1)
 def test_versioned_membership_key_rotation_and_revocation(self):
  ids,l,e=setup_engine();old=l.current.members["m1"].key_id;new=ReplicaIdentity.generate("m1");p2=l.rotate_key("m1",new,NOW);l.apply(p2);self.assertEqual(l.current.version,2);self.assertNotEqual(old,l.current.members["m1"].key_id)
  p3=l.revoke("m2",NOW);l.apply(p3);self.assertEqual(l.current.members["m2"].status,"REVOKED");self.assertNotIn("m2",l.trusted_keys())
 def test_partition_blocks_quorum_then_heal_allows_confirmation(self):
  ids,l,e=setup_engine();a=e.propose("REGION_SPLIT",{},"m0",NOW);net=PartitionedVotingNetwork(e,[{"m0","m1"},{"m2","m3"}]);net.vote_partition(a.action_id,"m0",NOW);self.assertEqual(a.state,"PENDING");net.heal();net.vote_partition(a.action_id,"m2",NOW);self.assertEqual(a.state,"CONFIRMED")
 def test_membership_change_uses_snapshot_version(self):
  ids,l,e=setup_engine();a=e.propose("MEMBERSHIP_CHANGE",{},"m0",NOW);p2=l.revoke("m2",NOW);l.apply(p2);e.confirm(a.action_id,"m1",NOW);e.confirm(a.action_id,"m2",NOW);self.assertEqual(a.state,"CONFIRMED")
  b=e.propose("MEMBERSHIP_CHANGE",{},"m0",NOW);self.assertRaises(ValueError,e.confirm,b.action_id,"m2",NOW)
if __name__=='__main__':unittest.main()
