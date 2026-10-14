import json,shutil,sqlite3,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from ncap_p0.organization import *
now=datetime(2026,1,1,tzinfo=timezone.utc);ids={x:ReplicaIdentity.generate(x) for x in 'abcde'};left_id=ReplicaIdentity.generate('replica-left');right_id=ReplicaIdentity.generate('replica-right')
def mr(x,v=1):return MemberRecord(x,'r',ids[x].public_key_bytes,ids[x].key_id,joined_version=v)
old=GovernancePolicy('m',1,'0'*64,{x:mr(x) for x in 'abcd'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'));new=GovernancePolicy('m',2,old.digest,{x:mr(x,2 if x=='e' else 1) for x in 'abce'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'));trust={x:i.public_key_bytes for x,i in ids.items()}|{left_id.replica_id:left_id.public_key_bytes,right_id.replica_id:right_id.public_key_bytes}
with tempfile.TemporaryDirectory() as tmp:
 a=Path(tmp)/'a';b=Path(tmp)/'b';c=sqlite3.connect(a);c.execute('PRAGMA foreign_keys=ON');s=SQLiteGovernanceStore(c);s.save_genesis(old,now);m=JointConsensusManager(MembershipLedger(old),s,'org',trust);j=m.propose(new,'a',now,ids['a']);action=j.action.action_id;c.close();shutil.copy2(a,b)
 def op(path):
  c=sqlite3.connect(path);c.execute('PRAGMA foreign_keys=ON');return c,JointConsensusManager(MembershipLedger(old),SQLiteGovernanceStore(c),'org',trust)
 ca,l=op(a);cb,r=op(b)
 for x in ('b','c'):l.submit_local_vote(action,'OLD',ids[x],now)
 for x in ('b','e'):r.submit_local_vote(action,'NEW',ids[x],now)
 one=NCAPAntiEntropySession.synchronize(l,r,left_id,right_id,now+timedelta(seconds=1));two=NCAPAntiEntropySession.synchronize(r,l,right_id,left_id,now+timedelta(seconds=2))
 print(json.dumps({'messages':[one['summary']['message_type'],one['request']['message_type'],one['response']['message_type']],'first_imported':one['imported'],'second_imported':two['imported'],'left_state':l.pending[action].action.state,'right_state':r.pending[action].action.state,'correlation_preserved':one['summary']['correlation_id']==one['request']['correlation_id']==one['response']['correlation_id']},indent=2));ca.close();cb.close()
