import unittest
from ncap_p0.organization import ReplicaIdentity,RegionalBFTCommittee,RegionalRoundManager,ByzantineLeaderBehavior

def manager():
 c=RegionalBFTCommittee("region-vision",[ReplicaIdentity.generate(f"v{i}") for i in range(4)]);return c,RegionalRoundManager(c,1,"0"*64)
class ViewChangeTests(unittest.TestCase):
 def test_silent_leader_triggers_view_change_and_commit(self):
  c,m=manager();old=m.leader;r=m.execute_with_recovery({"op":"adapt"},ByzantineLeaderBehavior.SILENT);self.assertTrue(r["committed"]);self.assertEqual(m.round,1);self.assertNotEqual(old,m.leader);self.assertGreaterEqual(len(m.new_views[0].voters),m.new_views[0].quorum_size)
 def test_invalid_leader_triggers_recovery(self):
  c,m=manager();r=m.execute_with_recovery({"op":"adapt"},ByzantineLeaderBehavior.INVALID);self.assertTrue(r["committed"]);self.assertEqual(m.round,1)
 def test_equivocating_leader_cannot_commit_conflicting_values(self):
  c,m=manager();bad=m.execute({"op":"adapt"},ByzantineLeaderBehavior.EQUIVOCATING);self.assertFalse(bad["committed"]);self.assertNotIn(1,c.committed);r=m.execute_with_recovery({"op":"adapt"},ByzantineLeaderBehavior.EQUIVOCATING);self.assertTrue(r["committed"])
 def test_view_change_requires_quorum(self):
  c,m=manager();votes=[m.request_view_change(v,1) for v in list(c.identities)[:2]]
  with self.assertRaises(ValueError):m.install_new_view(1,votes)
 def test_tampered_view_change_vote_rejected(self):
  c,m=manager();v=m.request_view_change(next(iter(c.identities)),1);v.signature="AAAA";self.assertFalse(m.verify_view_change(v))
 def test_locked_value_survives_view_change(self):
  c,m=manager();p=m.propose({"x":1});c.certificate(p,"PREPARE",[c.vote(p,"PREPARE",v) for v in c.identities]);cert=m.on_timeout();self.assertEqual(cert.highest_locked_digest,p.command_digest);q=m.propose({"x":2});self.assertRaises(ValueError,c.validate,q)
 def test_repeated_timeouts_rotate_leaders(self):
  c,m=manager();leaders=[m.leader];m.on_timeout();leaders.append(m.leader);m.on_timeout();leaders.append(m.leader);self.assertEqual(len(set(leaders)),3);self.assertEqual(m.round,2)
if __name__=="__main__":unittest.main()
