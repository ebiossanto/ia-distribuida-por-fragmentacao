import unittest
from ncap_p0.organization import (
    ReplicaIdentity, RegionalBFTCommittee, RegionalRoundManager, ByzantineLeaderBehavior,
    Proposal, sign_proposal, build_equivocation_proof, verify_equivocation_proof,
)


class EquivocationProofTests(unittest.TestCase):
    def setUp(self):
        self.identities = [ReplicaIdentity.generate(f"validator-{i}") for i in range(4)]
        self.committee = RegionalBFTCommittee("region-vision", self.identities)
        self.public = {i.replica_id: i.public_key_bytes for i in self.identities}
        self.leader = self.committee.proposer_for(1, 0)
        self.identity = self.committee.identities[self.leader]

    def proposals(self):
        a = Proposal.create("region-vision", 1, 0, "0" * 64, {"value": "A"}, self.leader)
        b = Proposal.create("region-vision", 1, 0, "0" * 64, {"value": "B"}, self.leader)
        return sign_proposal(a, self.identity), sign_proposal(b, self.identity)

    def test_two_conflicting_signed_proposals_form_valid_proof(self):
        a, b = self.proposals()
        proof = build_equivocation_proof(a, b, "validator-2", self.public)
        self.assertTrue(verify_equivocation_proof(proof, self.public))
        self.assertEqual(proof.accused_id, self.leader)

    def test_tampered_proposal_invalidates_proof(self):
        a, b = self.proposals()
        proof = build_equivocation_proof(a, b, "validator-2", self.public)
        proof.second.proposal.command["value"] = "C"
        self.assertFalse(verify_equivocation_proof(proof, self.public))

    def test_different_rounds_do_not_prove_equivocation(self):
        a, _ = self.proposals()
        other = Proposal.create("region-vision", 1, 1, "0" * 64, {"value": "B"}, self.leader)
        with self.assertRaises(ValueError):
            build_equivocation_proof(a, sign_proposal(other, self.identity), "validator-2", self.public)

    def test_same_value_does_not_prove_equivocation(self):
        a = Proposal.create("region-vision", 1, 0, "0" * 64, {"value": "A"}, self.leader)
        b = Proposal.create("region-vision", 1, 0, "0" * 64, {"value": "A"}, self.leader)
        with self.assertRaises(ValueError):
            build_equivocation_proof(sign_proposal(a, self.identity), sign_proposal(b, self.identity), "v2", self.public)

    def test_different_signers_do_not_prove_equivocation(self):
        a, b = self.proposals()
        alternate = next(i for i in self.identities if i.replica_id != self.leader)
        b.proposal.proposer_id = alternate.replica_id
        b = sign_proposal(b.proposal, alternate)
        with self.assertRaises(ValueError):
            build_equivocation_proof(a, b, "v2", self.public)

    def test_round_manager_records_proof_before_view_change(self):
        manager = RegionalRoundManager(self.committee, 1, "0" * 64)
        result = manager.execute({"operation": "adapt"}, ByzantineLeaderBehavior.EQUIVOCATING)
        self.assertFalse(result["committed"])
        self.assertEqual(len(manager.equivocation_proofs), 1)
        self.assertTrue(verify_equivocation_proof(result["proof"], self.public))
        self.assertNotIn(1, self.committee.committed)


if __name__ == "__main__": unittest.main()
