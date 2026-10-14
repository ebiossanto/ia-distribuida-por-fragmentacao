import json,sqlite3,tempfile
from datetime import datetime,timezone
from pathlib import Path
from ncap_p0.organization import ReplicaIdentity,MemberRecord,GovernancePolicy,MembershipLedger,SQLiteGovernanceStore,JointConsensusManager
now=datetime(2026,1,1,tzinfo=timezone.utc)
ids={x:ReplicaIdentity.generate(x) for x in 'abcde'}
def member(x,version=1):return MemberRecord(x,'region-a',ids[x].public_key_bytes,ids[x].key_id,joined_version=version)
old=GovernancePolicy('members',1,'0'*64,{x:member(x) for x in 'abcd'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'))
new=GovernancePolicy('members',2,old.digest,{x:member(x,2 if x=='e' else 1) for x in 'abce'},{'DEFAULT':2,'MEMBERSHIP_CHANGE':3},now.isoformat().replace('+00:00','Z'))
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'governance.db'
 conn=sqlite3.connect(path)
 try:
  conn.execute('PRAGMA foreign_keys=ON');store=SQLiteGovernanceStore(conn);store.save_genesis(old,now)
  ledger=MembershipLedger(old);manager=JointConsensusManager(ledger,store)
  joint=manager.propose(new,'a',now);aid=joint.action.action_id
  # P0.8c: só votos assinados - manager.vote() foi desativado de proposito.
  for x in ('a','b','c'):manager.submit_local_vote(aid,'OLD',ids[x],now)
  old_only=joint.action.state
  for x in ('a','b','e'):manager.submit_local_vote(aid,'NEW',ids[x],now)
  both=joint.action.state;manager.commit(aid,now)
  rows=[list(r) for r in conn.execute('SELECT version,state FROM membership_policies ORDER BY version')]
  conn.close();conn=sqlite3.connect(path);conn.execute('PRAGMA foreign_keys=ON')
  store=SQLiteGovernanceStore(conn);restored,_=store.load()
  print(json.dumps({'old_quorum_only':old_only,'both_quorums':both,'active_version':ledger.current.version,
                    'policy_rows':rows,'restored_version':restored.current.version,
                    'old_votes':sorted(joint.old_votes),'new_votes':sorted(joint.new_votes)},indent=2))
 finally:
  conn.close()
