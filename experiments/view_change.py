import json
from ncap_p0.organization import ReplicaIdentity,RegionalBFTCommittee,RegionalRoundManager,ByzantineLeaderBehavior
c=RegionalBFTCommittee("region-vision",[ReplicaIdentity.generate(f"validator-{i}") for i in range(4)])
m=RegionalRoundManager(c,1,"0"*64);old=m.leader;result=m.execute_with_recovery({"operation":"region-policy-update","value":.7},ByzantineLeaderBehavior.EQUIVOCATING)
print(json.dumps({"byzantine_leader":old,"new_round":m.round,"new_leader":m.leader,"view_change_quorum":m.new_views[0].quorum_size,"view_change_voters":m.new_views[0].voters,"committed":result["committed"],"commit_certificate":result["certificate"].certificate_digest},indent=2))
