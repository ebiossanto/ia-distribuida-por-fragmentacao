import shutil,sqlite3,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from ncap_p0.organization import (
 JointConsensusManager,MemberRecord,MembershipLedger,GovernancePolicy,ReplicaIdentity,SQLiteGovernanceStore,
 create_summary_envelope,create_request_from_summary,create_response_from_request,ingest_response,
 validate_sync_envelope,NCAPAntiEntropySession)
from ncap_p0.organization.anti_entropy_ncap import SUMMARY_TYPE,REQUEST_TYPE,RESPONSE_TYPE
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture():
 ids={x:ReplicaIdentity.generate(x) for x in 'abcde'}; peers={x:ReplicaIdentity.generate(f'replica-{x}') for x in 'lr'}
 oldm={x:MemberRecord(x,'r',ids[x].public_key_bytes,ids[x].key_id) for x in 'abcd'}
 old=GovernancePolicy('m',1,'0'*64,oldm,{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},NOW.isoformat().replace('+00:00','Z'))
 newm={x:oldm[x] for x in 'abc'};newm['e']=MemberRecord('e','r',ids['e'].public_key_bytes,ids['e'].key_id,joined_version=2)
 new=GovernancePolicy('m',2,old.digest,newm,{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},NOW.isoformat().replace('+00:00','Z'))
 trust={x:i.public_key_bytes for x,i in ids.items()}|{i.replica_id:i.public_key_bytes for i in peers.values()}
 return ids,peers,old,new,trust
class NCAPAntiEntropyTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name);self.a=root/'a.db';self.b=root/'b.db';self.ids,self.peers,self.old,self.new,self.trust=fixture()
  c=sqlite3.connect(self.a);c.execute('PRAGMA foreign_keys=ON');s=SQLiteGovernanceStore(c);s.save_genesis(self.old,NOW);m=JointConsensusManager(MembershipLedger(self.old),s,'org',self.trust);j=m.propose(self.new,'a',NOW,self.ids['a']);self.action=j.action.action_id;c.close();shutil.copy2(self.a,self.b);self.left=self.open(self.a);self.right=self.open(self.b)
 def open(self,p):
  c=sqlite3.connect(p);c.execute('PRAGMA foreign_keys=ON');m=JointConsensusManager(MembershipLedger(self.old),SQLiteGovernanceStore(c),'org',self.trust);m._c=c;return m
 def tearDown(self):self.left._c.close();self.right._c.close();self.tmp.cleanup()
 def test_summary_request_response_transports_only_missing(self):
  self.right.submit_local_vote(self.action,'OLD',self.ids['b'],NOW)
  summary=create_summary_envelope(self.right,self.peers['r'],self.peers['l'].replica_id,NOW);validate_sync_envelope(summary,self.trust,NOW,SUMMARY_TYPE)
  request=create_request_from_summary(self.left,summary,self.peers['l'],NOW);p=validate_sync_envelope(request,self.trust,NOW,REQUEST_TYPE);self.assertEqual(len(p['requests'][0]['message_ids']),1)
  response=create_response_from_request(self.right,request,self.peers['r'],NOW);validate_sync_envelope(response,self.trust,NOW,RESPONSE_TYPE)
  result=ingest_response(self.left,response,NOW);self.assertEqual(result['imported'],1)
 def test_tampered_summary_rejected(self):
  summary=create_summary_envelope(self.right,self.peers['r'],self.peers['l'].replica_id,NOW);summary['payload']['summaries'][0]['new_policy_digest']='f'*64
  with self.assertRaises(ValueError):validate_sync_envelope(summary,self.trust,NOW,SUMMARY_TYPE)
 def test_divergence_stops_before_response(self):
  self.right.pending[self.action].new_policy.digest='f'*64
  result=NCAPAntiEntropySession.synchronize(self.left,self.right,self.peers['l'],self.peers['r'],NOW)
  self.assertEqual(result['imported'],0);self.assertIsNone(result['response']);self.assertEqual(len(result['conflicts']),1)
 def test_replayed_response_imports_zero(self):
  self.right.submit_local_vote(self.action,'OLD',self.ids['b'],NOW)
  first=NCAPAntiEntropySession.synchronize(self.left,self.right,self.peers['l'],self.peers['r'],NOW);self.assertEqual(first['imported'],1)
  second=NCAPAntiEntropySession.synchronize(self.left,self.right,self.peers['l'],self.peers['r'],NOW+timedelta(seconds=1));self.assertEqual(second['imported'],0)
 def test_bidirectional_sessions_converge_and_confirm(self):
  for x in ('b','c'):self.left.submit_local_vote(self.action,'OLD',self.ids[x],NOW)
  for x in ('b','e'):self.right.submit_local_vote(self.action,'NEW',self.ids[x],NOW)
  NCAPAntiEntropySession.synchronize(self.left,self.right,self.peers['l'],self.peers['r'],NOW+timedelta(seconds=1))
  NCAPAntiEntropySession.synchronize(self.right,self.left,self.peers['r'],self.peers['l'],NOW+timedelta(seconds=2))
  self.assertEqual(self.left.pending[self.action].action.state,'CONFIRMED');self.assertEqual(self.right.pending[self.action].action.state,'CONFIRMED')
if __name__=='__main__':unittest.main()


class NCAPOpaqueCursorTests(NCAPAntiEntropyTests):
 def prepare(self):
  for electorate,member in (("OLD","b"),("OLD","c"),("NEW","b"),("NEW","e")):
   self.right.submit_local_vote(self.action,electorate,self.ids[member],NOW)
  summary=create_summary_envelope(self.right,self.peers['r'],self.peers['l'].replica_id,NOW)
  return create_request_from_summary(self.left,summary,self.peers['l'],NOW)
 def test_opaque_cursor_pages_frozen_snapshot(self):
  request=self.prepare()
  first=create_response_from_request(self.right,request,self.peers['r'],NOW,batch_size=2)
  page1=validate_sync_envelope(first,self.trust,NOW,RESPONSE_TYPE)['page']
  self.assertEqual(page1['item_count'],2);self.assertTrue(page1['has_more']);self.assertIsInstance(page1['next_cursor'],str)
  # Concurrently add a new envelope after page one. It must not enter this snapshot.
  second=create_response_from_request(self.right,request,self.peers['r'],NOW,cursor=page1['next_cursor'],batch_size=2)
  page2=validate_sync_envelope(second,self.trust,NOW,RESPONSE_TYPE)['page']
  self.assertEqual(page2['item_count'],2);self.assertEqual(page1['total_items'],page2['total_items']);self.assertEqual(page1['snapshot_digest'],page2['snapshot_digest']);self.assertFalse(page2['has_more'])
 def test_tampered_cursor_rejected(self):
  request=self.prepare();first=create_response_from_request(self.right,request,self.peers['r'],NOW,batch_size=2);cursor=first['payload']['page']['next_cursor']
  corrupted=cursor[:-2]+('AA' if cursor[-2:]!='AA' else 'BB')
  with self.assertRaises(ValueError):create_response_from_request(self.right,request,self.peers['r'],NOW,cursor=corrupted,batch_size=2)
 def test_cursor_bound_to_request(self):
  request=self.prepare();first=create_response_from_request(self.right,request,self.peers['r'],NOW,batch_size=2);cursor=first['payload']['page']['next_cursor']
  summary2=create_summary_envelope(self.right,self.peers['r'],self.peers['l'].replica_id,NOW);request2=create_request_from_summary(self.left,summary2,self.peers['l'],NOW)
  with self.assertRaises(ValueError):create_response_from_request(self.right,request2,self.peers['r'],NOW,cursor=cursor,batch_size=2)
 def test_batch_size_cannot_change_mid_snapshot(self):
  request=self.prepare();first=create_response_from_request(self.right,request,self.peers['r'],NOW,batch_size=2);cursor=first['payload']['page']['next_cursor']
  with self.assertRaises(ValueError):create_response_from_request(self.right,request,self.peers['r'],NOW,cursor=cursor,batch_size=3)
 def test_non_string_cursor_rejected(self):
  request=self.prepare()
  with self.assertRaises(ValueError):create_response_from_request(self.right,request,self.peers['r'],NOW,cursor=1,batch_size=2)

class NCAPPersistedSnapshotTests(NCAPAntiEntropyTests):
 def prepare_snapshot(self):
  for electorate,member in (("OLD","b"),("OLD","c"),("NEW","b"),("NEW","e")):
   self.right.submit_local_vote(self.action,electorate,self.ids[member],NOW)
  summary=create_summary_envelope(self.right,self.peers['r'],self.peers['l'].replica_id,NOW)
  request=create_request_from_summary(self.left,summary,self.peers['l'],NOW)
  first=create_response_from_request(self.right,request,self.peers['r'],NOW,batch_size=2)
  return request,first
 def test_cursor_is_short_and_snapshot_is_in_sqlite(self):
  request,first=self.prepare_snapshot();page=first['payload']['page'];cursor=page['next_cursor']
  self.assertLess(len(cursor),1000)
  snapshot=self.right.store.get_anti_entropy_snapshot(page['snapshot_id'])
  self.assertEqual(snapshot['item_count'],4);self.assertEqual(snapshot['snapshot_digest'],page['snapshot_digest'])
 def test_continuation_survives_responder_restart(self):
  request,first=self.prepare_snapshot();cursor=first['payload']['page']['next_cursor'];snapshot_id=first['payload']['page']['snapshot_id']
  self.right._c.close();self.right=self.open(self.b)
  second=create_response_from_request(self.right,request,self.peers['r'],NOW,cursor=cursor,batch_size=2)
  self.assertEqual(second['payload']['page']['snapshot_id'],snapshot_id);self.assertFalse(second['payload']['page']['has_more'])
 def test_deleted_snapshot_invalidates_cursor(self):
  request,first=self.prepare_snapshot();cursor=first['payload']['page']['next_cursor'];snapshot_id=first['payload']['page']['snapshot_id'];self.right.store.delete_anti_entropy_snapshot(snapshot_id)
  with self.assertRaises(ValueError):create_response_from_request(self.right,request,self.peers['r'],NOW,cursor=cursor,batch_size=2)
 def test_cursor_does_not_embed_message_ids(self):
  request,first=self.prepare_snapshot();cursor=first['payload']['page']['next_cursor']
  for message_id in self.right.store.joint_vote_message_ids(self.action):self.assertNotIn(message_id,cursor)
