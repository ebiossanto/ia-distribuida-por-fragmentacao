import json
from ncap_p0.organization import ReplicaIdentity,RegionalBFTCommittee,Proposal,OrganismDNA,ConsensusPolicy
mutation={"type":"DNA_MUTATION","rule":"reserve_general_capacity","value":.20}
certs=[];timeouts={}
for region in ["region-vision","region-audio","region-spatial","region-logic"]:
 c=RegionalBFTCommittee(region,[ReplicaIdentity.generate(f"{region}-v{i}") for i in range(4)]);p=Proposal.create(region,1,0,"0"*64,mutation,c.proposer_for(1,0));certs.append(c.run_honest_round(p));timeouts[region]=c.timeout_ms
dna=OrganismDNA("organism-demo",{"constitution":"NCAP","version":1});entry=dna.append(mutation,certs,[c.scope_id for c in certs])
print(json.dumps({"regional_quorums":{c.scope_id:{"votes":len(c.voters),"quorum":c.quorum_size,"fault_bound":c.fault_bound} for c in certs},"regional_timeouts_ms":timeouts,"global_quorum":entry.global_quorum,"dna_index":entry.index,"dna_head":entry.entry_digest,"verified":dna.verify(),"global_timeout_ms":ConsensusPolicy().timeout_ms(4,False)},indent=2))
