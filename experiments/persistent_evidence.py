import json,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from ncap_p0.organization import ReplicaIdentity,RegionalBFTCommittee,Proposal,sign_proposal,build_equivocation_proof,SQLiteOrganismStore,PersistentEvidenceRegistry
now=datetime(2026,1,1,tzinfo=timezone.utc)
validators=[ReplicaIdentity.generate(f"validator-{i}") for i in range(4)];c=RegionalBFTCommittee("region-vision",validators);leader=c.proposer_for(1,0);identity=c.identities[leader]
a=Proposal.create(c.region_id,1,0,"0"*64,{"value":"A"},leader);b=Proposal.create(c.region_id,1,0,"0"*64,{"value":"B"},leader);proof=build_equivocation_proof(sign_proposal(a,identity),sign_proposal(b,identity),"detector",c.public)
reporter=ReplicaIdentity.generate("replica-a");receiver=ReplicaIdentity.generate("replica-b")
with tempfile.TemporaryDirectory() as tmp:
 sa=SQLiteOrganismStore(Path(tmp)/"a.db");ra=PersistentEvidenceRegistry("organism-demo","replica-a",sa,reporter,{"replica-a":reporter.public_key_bytes},c.public,2);env=ra.publish(proof,now)
 sb=SQLiteOrganismStore(Path(tmp)/"b.db");rb=PersistentEvidenceRegistry("organism-demo","replica-b",sb,receiver,{"replica-a":reporter.public_key_bytes,"replica-b":receiver.public_key_bytes},c.public,2);_,inserted=rb.ingest(env,now+timedelta(seconds=1));rb.confirm(proof.proof_digest,"replica-a",now+timedelta(seconds=2));record=rb.confirm(proof.proof_digest,"replica-b",now+timedelta(seconds=3))
 sb.close();sb=SQLiteOrganismStore(Path(tmp)/"b.db");restored=sb.get_evidence(proof.proof_digest)
 print(json.dumps({"message_type":env["message_type"],"inserted":inserted,"proof_digest":proof.proof_digest,"status":restored["status"],"confirmers":restored["confirmers"],"survived_restart":restored is not None},indent=2));sa.close();sb.close()
