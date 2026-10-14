import json,shutil,sqlite3,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from ncap_p0.organization import ReplicaIdentity,MemberRecord,GovernancePolicy,MembershipLedger,SQLiteGovernanceStore,JointConsensusManager,JointAntiEntropy
now=datetime(2026,1,1,tzinfo=timezone.utc);ids={x:ReplicaIdentity.generate(x) for x in 'abcde'}
def member(x,v=1):return MemberRecord(x,'region-a',ids[x].public_key_bytes,ids[x].key_id,joined_version=v)
old=GovernancePolicy('members',1,'0'*64,{x:member(x) for x in 'abcd'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'))
new=GovernancePolicy('members',2,old.digest,{x:member(x,2 if x=='e' else 1) for x in 'abce'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'));trust={x:i.public_key_bytes for x,i in ids.items()}
with tempfile.TemporaryDirectory() as tmp:
 a=Path(tmp)/'a.db';b=Path(tmp)/'b.db';conn=sqlite3.connect(a);conn.execute('PRAGMA foreign_keys=ON');store=SQLiteGovernanceStore(conn);store.save_genesis(old,now);m=JointConsensusManager(MembershipLedger(old),store,'organism-demo',trust);j=m.propose(new,'a',now,ids['a']);action=j.action.action_id;conn.close();shutil.copy2(a,b)
 def open_manager(path):
  c=sqlite3.connect(path);c.execute('PRAGMA foreign_keys=ON');s=SQLiteGovernanceStore(c);x=JointConsensusManager(MembershipLedger(old),s,'organism-demo',trust);return c,x
 ca,left=open_manager(a);cb,right=open_manager(b)
 for x in ('b','c'):left.submit_local_vote(action,'OLD',ids[x],now)
 for x in ('b','e'):right.submit_local_vote(action,'NEW',ids[x],now)
 before=JointAntiEntropy.compare(left,right)[0];result=JointAntiEntropy.synchronize(left,right,now+timedelta(seconds=1));after=JointAntiEntropy.compare(left,right)[0]
 print(json.dumps({'missing_left_before':len(before.missing_locally),'missing_right_before':len(before.missing_remotely),'imported_left':result.imported_left,'imported_right':result.imported_right,'missing_after':len(after.missing_locally)+len(after.missing_remotely),'left_state':left.pending[action].action.state,'right_state':right.pending[action].action.state,'conflicts':len(result.conflicts)},indent=2));ca.close();cb.close()
