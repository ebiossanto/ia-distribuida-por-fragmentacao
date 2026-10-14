import json
from dataclasses import asdict
from ncap_p0.organization import ReplicaIdentity, RegionalBFTCommittee, RegionalRoundManager, ByzantineLeaderBehavior, verify_equivocation_proof

identities=[ReplicaIdentity.generate(f"validator-{i}") for i in range(4)]
committee=RegionalBFTCommittee("region-vision",identities)
manager=RegionalRoundManager(committee,1,"0"*64)
result=manager.execute({"operation":"regional-policy","value":.7},ByzantineLeaderBehavior.EQUIVOCATING)
proof=result["proof"]
valid=verify_equivocation_proof(proof,committee.public)
manager.on_timeout()
recovered=manager.execute({"operation":"regional-policy","value":.7},ByzantineLeaderBehavior.HONEST)
print(json.dumps({"proof_valid":valid,"accused":proof.accused_id,"slot":{"region":proof.scope_id,"height":proof.height,"round":proof.round},"conflicting_digests":[proof.first.proposal.command_digest,proof.second.proposal.command_digest],"proof_digest":proof.proof_digest,"committed_before_view_change":result["committed"],"new_round":manager.round,"new_leader":manager.leader,"committed_after_view_change":recovered["committed"]},indent=2))
