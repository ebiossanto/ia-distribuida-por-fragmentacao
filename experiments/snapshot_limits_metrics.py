import json,shutil,sqlite3,tempfile
from datetime import datetime,timezone
from pathlib import Path
from ncap_p0.organization import *
from ncap_p0.organization.anti_entropy_ncap import create_response_from_request,create_summary_envelope,create_request_from_summary
now=datetime(2026,1,1,tzinfo=timezone.utc);ids={x:ReplicaIdentity.generate(x) for x in 'abcde'};li=ReplicaIdentity.generate('left');ri=ReplicaIdentity.generate('right')
def mr(x,v=1):return MemberRecord(x,'r',ids[x].public_key_bytes,ids[x].key_id,joined_version=v)
old=MembershipPolicy('m',1,'0'*64,{x:mr(x) for x in 'abcd'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'));new=MembershipPolicy('m',2,old.digest,{x:mr(x,2 if x=='e' else 1) for x in 'abce'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'));trust={x:i.public_key_bytes for x,i in ids.items()}|{'left':li.public_key_bytes,'right':ri.public_key_bytes}
with tempfile.TemporaryDirectory() as tmp:
 a=Path(tmp)/'a';b=Path(tmp)/'b';c=sqlite3.connect(a);c.execute('PRAGMA foreign_keys=ON');s=SQLiteGovernanceStore(c);s.save_genesis(old,now);m=JointConsensusManager(MembershipLedger(old),s,'org',trust);j=m.propose(new,'a',now,ids['a']);action=j.action.action_id;c.close();shutil.copy2(a,b)
 def op(p):c=sqlite3.connect(p);c.execute('PRAGMA foreign_keys=ON');return c,JointConsensusManager(MembershipLedger(old),SQLiteGovernanceStore(c),'org',trust)
 ca,l=op(a);cb,r=op(b)
 for e,m in [('OLD','b'),('OLD','c'),('NEW','b'),('NEW','e')]:r.submit_local_vote(action,e,ids[m],now)
 request=create_request_from_summary(l,create_summary_envelope(r,ri,'left',now),li,now);limits=SnapshotStorageLimits(max_active_snapshots=1,max_items_per_snapshot=10,max_total_items=10,max_total_estimated_bytes=100000);first=create_response_from_request(r,request,ri,now,batch_size=2,storage_limits=limits);second=create_response_from_request(r,request,ri,now,batch_size=2,storage_limits=limits);metrics=r.store.snapshot_metrics()
 print(json.dumps({'limits':limits.__dict__,'first_evicted':r.store.get_anti_entropy_snapshot(first['payload']['page']['snapshot_id']) is None,'second_active':r.store.get_anti_entropy_snapshot(second['payload']['page']['snapshot_id']) is not None,'metrics':metrics},indent=2));ca.close();cb.close()
