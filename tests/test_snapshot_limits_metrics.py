import shutil,sqlite3,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from ncap_p0.organization import *
from ncap_p0.organization.anti_entropy_ncap import create_response_from_request,create_summary_envelope,create_request_from_summary
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
class SnapshotLimitsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name);self.a=root/'a';self.b=root/'b';self.ids={x:ReplicaIdentity.generate(x) for x in 'abcde'};self.li=ReplicaIdentity.generate('left');self.ri=ReplicaIdentity.generate('right')
  def mr(x,v=1):return MemberRecord(x,'r',self.ids[x].public_key_bytes,self.ids[x].key_id,joined_version=v)
  self.old=GovernancePolicy('m',1,'0'*64,{x:mr(x) for x in 'abcd'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},NOW.isoformat().replace('+00:00','Z'));self.new=GovernancePolicy('m',2,self.old.digest,{x:mr(x,2 if x=='e' else 1) for x in 'abce'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},NOW.isoformat().replace('+00:00','Z'));self.trust={x:i.public_key_bytes for x,i in self.ids.items()}|{'left':self.li.public_key_bytes,'right':self.ri.public_key_bytes}
  c=sqlite3.connect(self.a);c.execute('PRAGMA foreign_keys=ON');s=SQLiteGovernanceStore(c);s.save_genesis(self.old,NOW);m=JointConsensusManager(MembershipLedger(self.old),s,'org',self.trust);j=m.propose(self.new,'a',NOW,self.ids['a']);self.action=j.action.action_id;c.close();shutil.copy2(self.a,self.b);self.left=self.open(self.a);self.right=self.open(self.b)
  for e,m in [('OLD','b'),('OLD','c'),('NEW','b'),('NEW','e')]:self.right.submit_local_vote(self.action,e,self.ids[m],NOW)
 def open(self,p):c=sqlite3.connect(p);c.execute('PRAGMA foreign_keys=ON');m=JointConsensusManager(MembershipLedger(self.old),SQLiteGovernanceStore(c),'org',self.trust);m._c=c;return m
 def tearDown(self):self.left._c.close();self.right._c.close();self.tmp.cleanup()
 def request(self):return create_request_from_summary(self.left,create_summary_envelope(self.right,self.ri,'left',NOW),self.li,NOW)
 def test_per_snapshot_item_limit_rejects_and_counts(self):
  with self.assertRaises(SnapshotLimitExceeded):create_response_from_request(self.right,self.request(),self.ri,NOW,batch_size=2,storage_limits=SnapshotStorageLimits(max_items_per_snapshot=3))
  self.assertEqual(self.right.store.snapshot_metrics()['counters']['rejected_item_limit_total'],1)
 def test_lru_pressure_evicts_old_snapshot(self):
  limits=SnapshotStorageLimits(max_active_snapshots=1,max_items_per_snapshot=10,max_total_items=10,max_total_estimated_bytes=100000)
  first=create_response_from_request(self.right,self.request(),self.ri,NOW,batch_size=2,storage_limits=limits);first_id=first['payload']['page']['snapshot_id']
  second=create_response_from_request(self.right,self.request(),self.ri,NOW,batch_size=2,storage_limits=limits);second_id=second['payload']['page']['snapshot_id']
  self.assertIsNone(self.right.store.get_anti_entropy_snapshot(first_id));self.assertIsNotNone(self.right.store.get_anti_entropy_snapshot(second_id));self.assertEqual(self.right.store.snapshot_metrics()['counters']['deleted_pressure_total'],1)
 def test_metrics_report_gauges_and_counters(self):
  response=create_response_from_request(self.right,self.request(),self.ri,NOW,batch_size=2);metrics=self.right.store.snapshot_metrics()
  self.assertEqual(metrics['gauges']['active_snapshots'],1);self.assertEqual(metrics['gauges']['active_items'],4);self.assertGreater(metrics['gauges']['active_estimated_bytes'],0);self.assertEqual(metrics['counters']['created_total'],1);self.assertEqual(metrics['counters']['pages_served_total'],1)
 def test_expired_purge_updates_metrics(self):
  response=create_response_from_request(self.right,self.request(),self.ri,NOW,batch_size=2);sid=response['payload']['page']['snapshot_id'];self.right._c.execute("UPDATE anti_entropy_snapshots SET expires_at='2025-01-01T00:00:00Z' WHERE snapshot_id=?",(sid,));self.right._c.commit();removed=self.right.store.purge_expired_anti_entropy_snapshots('2026-01-01T00:00:00Z');self.assertEqual(removed,1);self.assertEqual(self.right.store.snapshot_metrics()['counters']['deleted_expired_total'],1)
if __name__=='__main__':unittest.main()
