"""Assinatura Ed25519 das versões de política e rotação de chave com sobreposição.

Fecha duas pendências registradas no diário de desenvolvimento:
  - "assinar cada versão da política";
  - "suportar rotação com período de sobreposição entre chaves".
"""
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from ncap_p0.organization import (
    GovernancePolicy,
    MemberRecord,
    MembershipLedger,
    ReplicaIdentity,
    policy_to_dict,
    policy_from_dict,
    policy_signing_bytes,
    sign_policy,
    verify_policy_signature,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
Z = NOW.isoformat().replace("+00:00", "Z")


def identities(count=4):
    return [ReplicaIdentity.generate(f"m{i}") for i in range(count)]


def members_from(ids):
    return {i.replica_id: MemberRecord(i.replica_id, "region-a",
                                       i.public_key_bytes, i.key_id)
            for i in ids}


def make_policy(ids, version=1, previous="0" * 64, quorums=None):
    return GovernancePolicy(
        "members", version, previous, members_from(ids),
        quorums or {"DEFAULT": 2, "MEMBERSHIP_CHANGE": 3}, Z,
    )


def public_keys(ids):
    return {i.replica_id: i.public_key_bytes for i in ids}


class PolicySignatureTests(unittest.TestCase):
    """Item 2: cada versão da política carrega uma assinatura Ed25519 verificável."""

    def setUp(self):
        self.ids = identities()
        self.keys = public_keys(self.ids)
        self.policy = make_policy(self.ids)

    def test_signed_policy_verifies(self):
        signed = sign_policy(self.policy, identity=self.ids[0])
        self.assertTrue(verify_policy_signature(signed, self.keys))

    def test_unsigned_policy_is_not_accepted(self):
        self.assertFalse(verify_policy_signature(self.policy, self.keys))

    def test_signing_bytes_do_not_mutate_the_policy(self):
        before = self.policy.signature
        sign_policy(self.policy, identity=self.ids[0])
        self.assertEqual(self.policy.signature, before)

    def test_tampered_member_breaks_signature(self):
        signed = sign_policy(self.policy, identity=self.ids[0])
        signed.members["m1"].status = "REVOKED"
        self.assertFalse(verify_policy_signature(signed, self.keys))

    def test_tampered_quorum_breaks_signature(self):
        signed = sign_policy(self.policy, identity=self.ids[0])
        signed.quorum_by_event["DEFAULT"] = 1
        self.assertFalse(verify_policy_signature(signed, self.keys))

    def test_tampered_digest_breaks_signature(self):
        signed = sign_policy(self.policy, identity=self.ids[0])
        forged = replace(signed, digest="0" * 64)
        self.assertFalse(verify_policy_signature(forged, self.keys))

    def test_unknown_signer_is_rejected(self):
        outsider = ReplicaIdentity.generate("outsider")
        signed = sign_policy(self.policy, identity=outsider)
        self.assertFalse(verify_policy_signature(signed, self.keys))

    def test_signature_cannot_be_reassigned_to_another_signer(self):
        signed = sign_policy(self.policy, identity=self.ids[0])
        forged = replace(signed, signer_id=self.ids[1].replica_id)
        self.assertFalse(verify_policy_signature(forged, self.keys))

    def test_truncated_signature_is_rejected(self):
        signed = sign_policy(self.policy, identity=self.ids[0])
        forged = replace(signed, signature=signed.signature[:-4])
        self.assertFalse(verify_policy_signature(forged, self.keys))

    def test_signing_bytes_are_deterministic(self):
        first = policy_signing_bytes(self.policy)
        second = policy_signing_bytes(make_policy(self.ids))
        self.assertEqual(first, second)


class SignedLedgerTests(unittest.TestCase):
    """O ledger só aceita versões assinadas quando `trusted_keys` é configurado."""

    def setUp(self):
        self.ids = identities()
        self.keys = public_keys(self.ids)
        self.genesis = make_policy(self.ids)

    def test_unsigned_genesis_is_refused_when_keys_are_configured(self):
        with self.assertRaises(ValueError):
            MembershipLedger(self.genesis, trusted_keys=self.keys)

    def test_signed_genesis_is_accepted(self):
        signed = sign_policy(self.genesis, identity=self.ids[0])
        ledger = MembershipLedger(signed, trusted_keys=self.keys)
        self.assertEqual(ledger.current.version, 1)

    def test_signing_ledger_signs_its_genesis(self):
        ledger = MembershipLedger(self.genesis, signer=self.ids[0], trusted_keys=self.keys)
        self.assertTrue(verify_policy_signature(ledger.current, self.keys))

    def test_apply_rejects_unsigned_version(self):
        ledger = MembershipLedger(sign_policy(self.genesis, identity=self.ids[0]),
                                  trusted_keys=self.keys)
        next_version = GovernancePolicy(
            "members", 2, ledger.current.digest, members_from(self.ids),
            {"DEFAULT": 2}, Z,
        )
        with self.assertRaises(ValueError):
            ledger.apply(next_version)
        self.assertEqual(ledger.current.version, 1)

    def test_apply_accepts_signed_version(self):
        ledger = MembershipLedger(sign_policy(self.genesis, identity=self.ids[0]),
                                  trusted_keys=self.keys)
        next_version = sign_policy(
            GovernancePolicy("members", 2, ledger.current.digest, members_from(self.ids),
                             {"DEFAULT": 2}, Z),
            identity=self.ids[1],
        )
        ledger.apply(next_version)
        self.assertEqual(ledger.current.version, 2)

    def test_rotations_from_a_signing_ledger_are_signed(self):
        ledger = MembershipLedger(self.genesis, signer=self.ids[0], trusted_keys=self.keys)
        rotated = ledger.rotate_key("m1", self.ids[2], NOW)
        self.assertTrue(verify_policy_signature(rotated, self.keys))
        ledger.apply(rotated)
        revoked = ledger.revoke("m2", NOW)
        self.assertTrue(verify_policy_signature(revoked, self.keys))

    def test_policy_survives_a_serialisation_roundtrip_with_its_signature(self):
        signed = sign_policy(self.genesis, identity=self.ids[0])
        restored = policy_from_dict(policy_to_dict(signed))
        self.assertEqual(restored.signature, signed.signature)
        self.assertEqual(restored.signer_id, signed.signer_id)
        self.assertEqual(restored.digest, signed.digest)
        self.assertTrue(verify_policy_signature(restored, self.keys))

    def test_ledger_without_configuration_keeps_working(self):
        # Compatibilidade: sem `signer` nem `trusted_keys` nada é exigido.
        ledger = MembershipLedger(self.genesis)
        ledger.apply(ledger.rotate_key("m1", self.ids[2], NOW))
        self.assertEqual(ledger.current.version, 2)


class KeyRotationOverlapTests(unittest.TestCase):
    """Item 3: duas chaves válidas durante a janela de sobreposição."""

    def setUp(self):
        self.ids = identities()
        self.genesis = make_policy(self.ids)
        self.ledger = MembershipLedger(self.genesis)
        self.old_key = self.ledger.current.members["m1"].public_key
        self.old_key_id = self.ledger.current.members["m1"].key_id
        self.new_identity = ReplicaIdentity.generate("m1")
        self.new_key = self.new_identity.public_key_bytes

    def apply_rotation(self, **kwargs):
        policy = self.ledger.rotate_key("m1", self.new_identity, NOW, **kwargs)
        self.ledger.apply(policy)
        return policy

    def test_rotation_without_overlap_replaces_the_key_immediately(self):
        self.apply_rotation()
        keys = self.ledger.accepted_keys(NOW)["m1"]
        self.assertEqual(keys, [self.new_key])
        self.assertFalse(self.ledger.is_key_valid("m1", self.old_key, NOW))
        self.assertTrue(self.ledger.is_key_valid("m1", self.new_key, NOW))

    def test_both_keys_are_accepted_during_the_grace_window(self):
        self.apply_rotation(overlap_seconds=60)
        for offset in (0, 30, 59):
            moment = NOW + timedelta(seconds=offset)
            self.assertTrue(self.ledger.is_key_valid("m1", self.old_key, moment),
                            f"chave antiga rejeitada {offset}s após a rotação")
            self.assertTrue(self.ledger.is_key_valid("m1", self.new_key, moment))

    def test_previous_key_expires_when_the_window_closes(self):
        self.apply_rotation(overlap_seconds=60)
        moment = NOW + timedelta(seconds=60)
        self.assertFalse(self.ledger.is_key_valid("m1", self.old_key, moment))
        self.assertTrue(self.ledger.is_key_valid("m1", self.new_key, moment))

    def test_new_key_is_valid_immediately_even_with_overlap(self):
        self.apply_rotation(overlap_seconds=300)
        self.assertTrue(self.ledger.is_key_valid("m1", self.new_key, NOW))

    def test_rotation_records_the_previous_key_id(self):
        policy = self.apply_rotation(overlap_seconds=60)
        member = policy.members["m1"]
        self.assertEqual(member.previous_key_id, self.old_key_id)
        self.assertNotEqual(member.key_id, self.old_key_id)
        self.assertIsNotNone(member.rotation_grace_until)
        self.assertIsNotNone(member.previous_public_key)

    def test_a_second_rotation_supersedes_the_running_grace(self):
        self.apply_rotation(overlap_seconds=3600)
        third = ReplicaIdentity.generate("m1")
        self.ledger.apply(self.ledger.rotate_key("m1", third, NOW, overlap_seconds=60))
        keys = self.ledger.accepted_keys(NOW)["m1"]
        self.assertIn(third.public_key_bytes, keys)
        # A chave da rotação anterior ainda goza da nova janela...
        self.assertIn(self.new_key, keys)
        # ...mas a primeira chave já saiu de circulação.
        self.assertNotIn(self.old_key, keys)

    def test_revoked_member_exposes_no_keys(self):
        self.apply_rotation(overlap_seconds=3600)
        self.ledger.apply(self.ledger.revoke("m1", NOW))
        self.assertNotIn("m1", self.ledger.accepted_keys(NOW))
        self.assertFalse(self.ledger.is_key_valid("m1", self.new_key, NOW))

    def test_revoked_member_cannot_be_reactivated_by_rotation(self):
        self.ledger.apply(self.ledger.revoke("m1", NOW))
        with self.assertRaises(ValueError):
            self.ledger.rotate_key("m1", self.new_identity, NOW)
        self.assertEqual(self.ledger.current.members["m1"].status, "REVOKED")

    def test_other_members_are_unaffected(self):
        self.apply_rotation(overlap_seconds=60)
        keys = self.ledger.accepted_keys(NOW)
        self.assertEqual(keys["m0"], [self.ledger.current.members["m0"].public_key])

    def test_overlap_survives_a_serialisation_roundtrip(self):
        policy = self.apply_rotation(overlap_seconds=60)
        restored = policy_from_dict(policy_to_dict(policy))
        self.assertEqual(restored.members["m1"].previous_public_key,
                         policy.members["m1"].previous_public_key)
        self.assertEqual(restored.members["m1"].rotation_grace_until,
                         policy.members["m1"].rotation_grace_until)
        self.assertEqual(restored.digest, policy.digest)


if __name__ == "__main__":
    unittest.main()
