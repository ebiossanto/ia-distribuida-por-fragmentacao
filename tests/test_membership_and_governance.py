"""Rodada P0.8 — governança de eventos, membros e chaves.

Cobre três frentes:

1. **Política de membros** versionada, encadeada e assinada (quem vota, com que quorum).
2. **Estados formais de confirmação**: ``PENDING``, ``CONFIRMED``, ``REJECTED``, ``EXPIRED``.
3. **Tranca estrutural**: ``SUBSTITUTION_CREATED``, ``REGION_SPLIT`` e ``REGION_MERGE``
   só têm efeito depois que o quorum é atingido.

Todos os testes usam ``now`` explícito: a governança é determinística, nunca
depende do relógio de parede.
"""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ncap_p0.organization import (
    CONFIRMATION_CONFIRMED,
    CONFIRMATION_EXPIRED,
    CONFIRMATION_PENDING,
    CONFIRMATION_REJECTED,
    Group,
    MembershipPolicy,
    OrganismRegistryReplica,
    RegistryPolicy,
    RegionFormationConfig,
    ReplicaIdentity,
    SQLiteOrganismStore,
    build_region,
    decode_membership_policy_envelope,
    registry_event_envelope,
    sign_membership_policy,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
ORGANISM = "organism-gov"


def later(seconds: int) -> datetime:
    return NOW + timedelta(seconds=seconds)


def make_region(region_id: str, primary: str, competence: dict, organism: str = ORGANISM):
    group = Group(f"group-{region_id}", ["c1", "c2", "c3"], primary, competence,
                  {primary: 3}, ["node"], .8, .8, "ACTIVE")
    return build_region(region_id, organism, [group], RegionFormationConfig(min_groups=1))


def registry_policy() -> RegistryPolicy:
    # Limiares baixos de propósito: o alvo aqui é a governança, não a saúde.
    return RegistryPolicy(substitution_ttl_seconds=120, substitute_min_affinity=0.15,
                          observer_quorum=1, failure_windows=1, recovery_windows=1)


def trust_all(replicas) -> None:
    for replica in replicas:
        for other in replicas:
            replica.trust_replica(other.replica_id, other.identity.public_key_bytes)


def deliver_event(author, receiver, event, now):
    envelope = registry_event_envelope(source=author.replica_id,
                                       organism_id=author.organism_id,
                                       event=event, identity=author.identity, now=now)
    return receiver.ingest_event_envelope(envelope, now)


class MembershipPolicyTests(unittest.TestCase):
    """Política de membros: declaração, quorums, assinatura e cadeia de versões."""

    def setUp(self):
        self.identities = [ReplicaIdentity.generate(f"replica-{i}") for i in range(3)]

    def test_declared_policy_lists_active_members(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities, default_quorum=2)
        self.assertTrue(policy.declared)
        self.assertEqual(policy.active_member_ids(), ["replica-0", "replica-1", "replica-2"])
        self.assertTrue(all(policy.is_eligible(i.replica_id) for i in self.identities))

    def test_quorum_is_clamped_to_active_members(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities, default_quorum=5)
        self.assertEqual(policy.quorum_for("REGION_DEGRADED"), 3)
        self.assertEqual(policy.with_revoked("replica-2").quorum_for("REGION_DEGRADED"), 2)

    def test_revoked_member_is_not_eligible(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities).with_revoked("replica-1")
        self.assertFalse(policy.is_eligible("replica-1"))
        self.assertTrue(policy.is_eligible("replica-0"))

    def test_policy_rejects_quorum_for_non_critical_event(self):
        with self.assertRaises(ValueError):
            MembershipPolicy.declare(ORGANISM, [self.identities[0]],
                                     quorum_by_event={"SNAPSHOT_MERGED": 2})

    def test_policy_rejects_non_positive_quorum(self):
        with self.assertRaises(ValueError):
            MembershipPolicy.declare(ORGANISM, [self.identities[0]], default_quorum=0)

    def test_policy_rejects_member_key_mismatch(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities)
        raw = policy.to_dict()
        raw["members"]["replica-0"]["replica_id"] = "replica-1"
        with self.assertRaises(ValueError):
            MembershipPolicy.from_dict(raw).validate()

    def test_policy_rejects_without_active_members(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities)
        clone = MembershipPolicy.from_dict(policy.to_dict())
        for member in clone.members.values():
            member.status = "REVOKED"
        with self.assertRaises(ValueError):
            clone.validate()

    def test_signed_policy_roundtrip(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities, version=1)
        trusted = {i.replica_id: i.public_key_bytes for i in self.identities}
        signed = sign_membership_policy(policy, identity=self.identities[0], now=NOW)
        signer, decoded = decode_membership_policy_envelope(
            signed, trusted, organism_id=ORGANISM, previous_digest=None)
        self.assertEqual(signer, "replica-0")
        self.assertEqual(decoded.digest(), policy.digest())

    def test_tampered_policy_fails_digest_check(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities, version=1)
        trusted = {i.replica_id: i.public_key_bytes for i in self.identities}
        signed = sign_membership_policy(policy, identity=self.identities[0], now=NOW)
        signed["policy"]["members"]["replica-0"]["status"] = "REVOKED"
        with self.assertRaises(ValueError):
            decode_membership_policy_envelope(signed, trusted, organism_id=ORGANISM,
                                              previous_digest=None)

    def test_unsigned_policy_is_rejected(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities, version=1)
        trusted = {i.replica_id: i.public_key_bytes for i in self.identities}
        signed = sign_membership_policy(policy, identity=self.identities[0], now=NOW)
        signed.pop("auth")
        with self.assertRaises(ValueError):
            decode_membership_policy_envelope(signed, trusted, organism_id=ORGANISM,
                                              previous_digest=None)

    def test_policy_from_another_organism_is_rejected(self):
        policy = MembershipPolicy.declare(ORGANISM, self.identities, version=1)
        trusted = {i.replica_id: i.public_key_bytes for i in self.identities}
        signed = sign_membership_policy(policy, identity=self.identities[0], now=NOW)
        with self.assertRaises(ValueError):
            decode_membership_policy_envelope(signed, trusted, organism_id="organism-other",
                                              previous_digest=None)

    def test_policy_chain_mismatch_is_rejected(self):
        v1 = MembershipPolicy.declare(ORGANISM, self.identities, version=1)
        v2 = MembershipPolicy.declare(ORGANISM, self.identities, version=2,
                                      previous_digest=v1.digest())
        trusted = {i.replica_id: i.public_key_bytes for i in self.identities}
        signed = sign_membership_policy(v2, identity=self.identities[0], now=NOW)
        # Quem adota exige a digest da versão vigente; cadeia quebrada é recusada.
        with self.assertRaises(ValueError):
            decode_membership_policy_envelope(signed, trusted, organism_id=ORGANISM,
                                              previous_digest="digest-que-nao-existe")


class GovernedReplicaTests(unittest.TestCase):
    """Réplicas sob política declarada: elegibilidade, quorum e tranca estrutural."""

    def setUp(self):
        self.identities = [ReplicaIdentity.generate(f"replica-{i}") for i in range(3)]

    def policy(self, **kwargs):
        params = {"default_quorum": 2, "confirmation_ttl_seconds": 120}
        params.update(kwargs)
        return MembershipPolicy.declare(ORGANISM, self.identities, **params)

    def replicas(self, policy, **kwargs):
        built = [OrganismRegistryReplica(i.replica_id, ORGANISM, registry_policy(),
                                         identity=i,
                                         membership=MembershipPolicy.from_dict(policy.to_dict()),
                                         **kwargs)
                 for i in self.identities]
        trust_all(built)
        return built

    def degrade_regions(self, replica, now):
        degraded = make_region("region-vision", "vision", {"vision": .9, "spatial": .5})
        degraded.state = "DEGRADED"
        replica.publish_region(degraded, now)
        spare = make_region("region-spatial", "spatial", {"vision": .55, "spatial": .9})
        spare.state = "ACTIVE"
        replica.publish_region(spare, now)

    def confirm(self, author, voter, event, now, decision="CONFIRM"):
        deliver_event(author, voter, event, now)
        vote = voter.create_confirmation(event, author.replica_id, now, decision=decision)
        return author.ingest_confirmation(vote, now)

    # -- política adotada em tempo de execução --------------------------------

    def test_first_policy_can_be_adopted_by_any_trusted_replica(self):
        replicas = self.replicas(self.policy())
        declared = MembershipPolicy.declare(
            ORGANISM, [r.identity for r in replicas], version=2,
            previous_digest=replicas[1].membership.digest())
        signed = sign_membership_policy(declared, identity=replicas[0].identity, now=NOW)
        adopted = replicas[1].set_membership(signed, NOW)
        self.assertEqual(adopted.version, 2)
        self.assertTrue(replicas[1].membership.declared)
        self.assertIn("MEMBERSHIP_CHANGED", [e.event_type for e in replicas[1].events])

    def test_policy_change_requires_signature_of_active_member(self):
        replicas = self.replicas(self.policy())
        v2 = MembershipPolicy.declare(ORGANISM, [self.identities[0], self.identities[1]],
                                      version=2, previous_digest=replicas[0].membership.digest())
        signed_v2 = sign_membership_policy(v2, identity=self.identities[0], now=NOW)
        replicas[0].set_membership(signed_v2, NOW)

        # replica-2 foi revogada pela v2: sua assinatura não pode mais mudar a política.
        v3 = MembershipPolicy.declare(ORGANISM, self.identities, version=3,
                                      previous_digest=replicas[0].membership.digest())
        signed_v3 = sign_membership_policy(v3, identity=self.identities[2], now=NOW)
        with self.assertRaises(ValueError):
            replicas[0].set_membership(signed_v3, NOW)

    def test_revoked_member_cannot_vote(self):
        replicas = self.replicas(self.policy())
        self.degrade_regions(replicas[0], NOW)
        lease = replicas[0].create_substitution("region-vision", later(1))
        event = replicas[0].events[-1]
        deliver_event(replicas[0], replicas[1], event, later(1))
        vote = replicas[1].create_confirmation(event, "replica-0", later(1))

        v2 = MembershipPolicy.declare(ORGANISM, [self.identities[0], self.identities[2]],
                                      version=2, previous_digest=replicas[0].membership.digest())
        replicas[0].set_membership(sign_membership_policy(v2, identity=self.identities[0],
                                                          now=later(2)), later(2))

        with self.assertRaises(ValueError):
            replicas[0].ingest_confirmation(vote, later(3))
        self.assertEqual(replicas[0].leases[lease.lease_id].status, "PENDING")

    def test_policy_change_mid_vote_drops_revoked_votes(self):
        policy = self.policy(default_quorum=2, quorum_by_event={"SUBSTITUTION_CREATED": 3})
        replicas = self.replicas(policy)
        self.degrade_regions(replicas[0], NOW)
        replicas[0].create_substitution("region-vision", later(1))
        event = replicas[0].events[-1]
        self.confirm(replicas[0], replicas[1], event, later(1))
        self.assertEqual(replicas[0].confirmation_status(event.event_id, later(1))["count"], 2)

        v2 = MembershipPolicy.declare(ORGANISM, [self.identities[0], self.identities[2]],
                                      version=2, default_quorum=2,
                                      quorum_by_event={"SUBSTITUTION_CREATED": 3},
                                      previous_digest=replicas[0].membership.digest())
        replicas[0].set_membership(sign_membership_policy(v2, identity=self.identities[0],
                                                          now=later(2)), later(2))

        status = replicas[0].confirmation_status(event.event_id, later(2))
        self.assertEqual(status["count"], 1)
        self.assertEqual(status["state"], CONFIRMATION_PENDING)

    def test_restart_drops_votes_from_revoked_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.sqlite3"
            store = SQLiteOrganismStore(path)
            self.identities[0] = store.load_or_create_identity("replica-0")
            policy = MembershipPolicy.declare(ORGANISM, self.identities)
            replica = OrganismRegistryReplica("replica-0", ORGANISM, registry_policy(),
                                              store=store, membership=policy)
            self.degrade_regions(replica, NOW)
            replica.create_substitution("region-vision", later(1))
            event = replica.events[-1]

            voter = OrganismRegistryReplica(
                "replica-1", ORGANISM, registry_policy(),
                identity=self.identities[1],
                trusted_keys={"replica-0": self.identities[0].public_key_bytes})
            envelope = registry_event_envelope(source="replica-0", organism_id=ORGANISM,
                                               event=event, identity=self.identities[0],
                                               now=later(1))
            voter.ingest_event_envelope(envelope, later(1))
            replica.ingest_confirmation(
                voter.create_confirmation(event, "replica-0", later(1)), later(1))
            self.assertEqual(replica.confirmation_status(event.event_id, later(1))["count"], 2)
            replica.store.close()

            # Reinício sob nova política que revoga replica-1: o voto não vale mais.
            store2 = SQLiteOrganismStore(path)
            v2 = MembershipPolicy.declare(ORGANISM,
                                          [self.identities[0], self.identities[2]])
            reopened = OrganismRegistryReplica("replica-0", ORGANISM, registry_policy(),
                                               store=store2, membership=v2)
            status = reopened.confirmation_status(event.event_id, later(1))
            self.assertEqual(status["count"], 1)
            self.assertEqual(status["state"], CONFIRMATION_PENDING)
            store2.close()

    # -- estados formais ------------------------------------------------------

    def test_confirmation_state_progresses_to_confirmed(self):
        policy = self.policy(quorum_by_event={"SUBSTITUTION_CREATED": 3})
        replicas = self.replicas(policy)
        self.degrade_regions(replicas[0], NOW)
        replicas[0].create_substitution("region-vision", later(1))
        event = replicas[0].events[-1]
        self.assertEqual(replicas[0].confirmation_status(event.event_id, later(1))["state"],
                         CONFIRMATION_PENDING)
        self.confirm(replicas[0], replicas[1], event, later(1))
        self.confirm(replicas[0], replicas[2], event, later(2))
        status = replicas[0].confirmation_status(event.event_id, later(2))
        self.assertEqual(status["state"], CONFIRMATION_CONFIRMED)
        self.assertEqual(status["decided_at"], later(2).isoformat().replace("+00:00", "Z"))

    def test_quorum_of_one_applies_structural_change_immediately(self):
        replicas = self.replicas(self.policy(default_quorum=1))
        self.degrade_regions(replicas[0], NOW)
        lease = replicas[0].create_substitution("region-vision", later(1))
        self.assertEqual(replicas[0].leases[lease.lease_id].status, "ACTIVE")
        self.assertEqual(replicas[0].route_for("region-vision", later(2)), ["region-spatial"])

    def test_rejected_change_never_takes_effect(self):
        replicas = self.replicas(self.policy())
        self.degrade_regions(replicas[0], NOW)
        lease = replicas[0].create_substitution("region-vision", later(1))
        event = replicas[0].events[-1]
        self.confirm(replicas[0], replicas[1], event, later(1), decision="REJECT")
        self.confirm(replicas[0], replicas[2], event, later(2), decision="REJECT")
        self.assertEqual(replicas[0].confirmation_status(event.event_id, later(2))["state"],
                         CONFIRMATION_REJECTED)
        self.assertEqual(replicas[0].leases[lease.lease_id].status, CONFIRMATION_REJECTED)
        self.assertEqual(replicas[0].route_for("region-vision", later(2)), [])

    def test_expired_change_is_never_applied(self):
        replicas = self.replicas(self.policy(quorum_by_event={"SUBSTITUTION_CREATED": 3}))
        self.degrade_regions(replicas[0], NOW)
        lease = replicas[0].create_substitution("region-vision", later(1))
        event = replicas[0].events[-1]
        self.confirm(replicas[0], replicas[1], event, later(1))
        # Partição: replica-2 nunca recebe o evento nem vota.
        status = replicas[0].confirmation_status(event.event_id, later(200))
        self.assertEqual(status["state"], CONFIRMATION_EXPIRED)
        self.assertEqual(replicas[0].leases[lease.lease_id].status, CONFIRMATION_EXPIRED)
        self.assertEqual(replicas[0].route_for("region-vision", later(200)), [])

    def test_confirmation_window_closes_after_decision(self):
        replicas = self.replicas(self.policy())
        self.degrade_regions(replicas[0], NOW)
        replicas[0].create_substitution("region-vision", later(1))
        event = replicas[0].events[-1]
        self.confirm(replicas[0], replicas[1], event, later(1))
        deliver_event(replicas[0], replicas[2], event, later(1))
        vote = replicas[2].create_confirmation(event, "replica-0", later(1))
        with self.assertRaises(ValueError):
            replicas[0].ingest_confirmation(vote, later(5))

    def test_confirmer_cannot_change_vote(self):
        replicas = self.replicas(self.policy(quorum_by_event={"SUBSTITUTION_CREATED": 3}))
        self.degrade_regions(replicas[0], NOW)
        replicas[0].create_substitution("region-vision", later(1))
        event = replicas[0].events[-1]
        deliver_event(replicas[0], replicas[1], event, later(1))
        first = replicas[1].create_confirmation(event, "replica-0", later(1))
        replicas[0].ingest_confirmation(first, later(1))
        second = replicas[1].create_confirmation(event, "replica-0", later(2), decision="REJECT")
        with self.assertRaises(ValueError):
            replicas[0].ingest_confirmation(second, later(2))

    def test_non_member_event_is_rejected(self):
        replicas = self.replicas(self.policy())
        replicas[1].publish_region(make_region("region-vision", "vision", {"vision": .9}), NOW)
        event = replicas[1].events[-1]
        outsider = OrganismRegistryReplica("intruso", ORGANISM, registry_policy(),
                                           identity=ReplicaIdentity.generate("intruso"))
        replicas[0].trust_replica("intruso", outsider.identity.public_key_bytes)
        envelope = registry_event_envelope(source="intruso", organism_id=ORGANISM,
                                           event=event, identity=outsider.identity, now=NOW)
        with self.assertRaises(ValueError):
            replicas[0].ingest_event_envelope(envelope, NOW)

    # -- tranca estrutural: split e merge -------------------------------------

    def test_split_is_not_published_before_quorum(self):
        replicas = self.replicas(self.policy())
        replica = replicas[0]
        source = make_region("region-vision", "vision", {"vision": .9, "spatial": .5})
        replica.publish_region(source, NOW)
        event = replica.propose_split(
            "region-vision",
            [make_region("region-vision-a", "vision", {"vision": .95, "logic": .2}),
             make_region("region-vision-b", "spatial", {"vision": .4, "spatial": .8})],
            now=later(1))
        self.assertEqual(event.event_type, "REGION_SPLIT")
        self.assertEqual(replica.records["region-vision"].region.state, "ACTIVE")
        self.assertNotIn("region-vision-a", replica.records)

    def test_confirmed_split_publishes_results_and_retires_source(self):
        replicas = self.replicas(self.policy())
        replica = replicas[0]
        replica.publish_region(make_region("region-vision", "vision",
                                           {"vision": .9, "spatial": .5}), NOW)
        event = replica.propose_split(
            "region-vision",
            [make_region("region-vision-a", "vision", {"vision": .95, "logic": .2}),
             make_region("region-vision-b", "spatial", {"vision": .4, "spatial": .8})],
            now=later(1))
        self.assertTrue(self.confirm(replica, replicas[1], event, later(2)))
        self.assertEqual(replica.records["region-vision"].region.state, "RETIRED")
        self.assertIn("region-vision-a", replica.records)
        self.assertIn("region-vision-b", replica.records)

    def test_confirmed_merge_publishes_merged_region(self):
        replicas = self.replicas(self.policy())
        replica = replicas[0]
        replica.publish_region(make_region("region-vision", "vision",
                                           {"vision": .9, "spatial": .5}), NOW)
        replica.publish_region(make_region("region-spatial", "spatial",
                                           {"vision": .5, "spatial": .9}), NOW)
        merged = make_region("region-visual-spatial", "vision",
                             {"vision": .8, "spatial": .7})
        event = replica.propose_merge(["region-vision", "region-spatial"], merged,
                                      now=later(1))
        self.assertNotIn("region-visual-spatial", replica.records)
        self.assertTrue(self.confirm(replica, replicas[1], event, later(2)))
        self.assertIn("region-visual-spatial", replica.records)
        self.assertEqual(replica.records["region-vision"].region.state, "RETIRED")
        self.assertEqual(replica.records["region-spatial"].region.state, "RETIRED")

    def test_expired_split_is_never_applied(self):
        replicas = self.replicas(self.policy(quorum_by_event={"REGION_SPLIT": 3}))
        replica = replicas[0]
        replica.publish_region(make_region("region-vision", "vision",
                                           {"vision": .9, "spatial": .5}), NOW)
        replica.propose_split("region-vision",
                              [make_region("region-vision-a", "vision", {"vision": .95})],
                              now=later(1))
        self.assertEqual(replica.confirmation_status(replica.events[-1].event_id,
                                                     later(200))["state"],
                         CONFIRMATION_EXPIRED)
        self.assertNotIn("region-vision-a", replica.records)
        self.assertEqual(replica.records["region-vision"].region.state, "ACTIVE")

    def test_proposal_input_validation(self):
        replicas = self.replicas(self.policy())
        replica = replicas[0]
        replica.publish_region(make_region("region-vision", "vision",
                                           {"vision": .9, "spatial": .5}), NOW)
        with self.assertRaises(KeyError):
            replica.propose_split("region-inexistente",
                                  [make_region("x", "vision", {"vision": .9})], now=NOW)
        with self.assertRaises(ValueError):
            replica.propose_split("region-vision", [], now=NOW)
        with self.assertRaises(ValueError):
            replica.propose_merge(["region-vision"],
                                  make_region("region-x", "vision", {"vision": .9}), now=NOW)
        with self.assertRaises(ValueError):
            replica.propose_split(
                "region-vision",
                [make_region("region-outro", "vision", {"vision": .9},
                             organism="organism-outro")], now=NOW)

    def test_structural_change_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.sqlite3"
            store = SQLiteOrganismStore(path)
            self.identities[0] = store.load_or_create_identity("replica-0")
            policy = MembershipPolicy.declare(ORGANISM, self.identities)
            replica = OrganismRegistryReplica("replica-0", ORGANISM, registry_policy(),
                                              store=store, membership=policy)
            self.degrade_regions(replica, NOW)
            lease = replica.create_substitution("region-vision", later(1))
            self.assertEqual(replica.leases[lease.lease_id].status, CONFIRMATION_PENDING)
            replica.store.close()

            store2 = SQLiteOrganismStore(path)
            reopened = OrganismRegistryReplica("replica-0", ORGANISM, registry_policy(),
                                               store=store2, membership=policy)
            self.assertEqual(len(reopened.pending_changes), 1)
            self.assertEqual(reopened.leases[lease.lease_id].status, CONFIRMATION_PENDING)
            self.assertEqual(reopened.route_for("region-vision", later(2)), [])
            store2.close()

    def test_confirmed_state_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.sqlite3"
            store = SQLiteOrganismStore(path)
            self.identities[0] = store.load_or_create_identity("replica-0")
            policy = MembershipPolicy.declare(ORGANISM, self.identities)
            replica = OrganismRegistryReplica("replica-0", ORGANISM, registry_policy(),
                                              store=store, membership=policy)
            self.degrade_regions(replica, NOW)
            lease = replica.create_substitution("region-vision", later(1))
            event = replica.events[-1]
            voter = OrganismRegistryReplica("replica-1", ORGANISM, registry_policy(),
                                            identity=self.identities[1],
                                            membership=MembershipPolicy.from_dict(
                                                policy.to_dict()))
            envelope = registry_event_envelope(source="replica-0", organism_id=ORGANISM,
                                               event=event, identity=self.identities[0],
                                               now=later(1))
            voter.ingest_event_envelope(envelope, later(1))
            replica.ingest_confirmation(
                voter.create_confirmation(event, "replica-0", later(1)), later(1))
            self.assertEqual(replica.leases[lease.lease_id].status, "ACTIVE")
            event_id = event.event_id
            replica.store.close()

            store2 = SQLiteOrganismStore(path)
            reopened = OrganismRegistryReplica("replica-0", ORGANISM, registry_policy(),
                                               store=store2,
                                               membership=MembershipPolicy.from_dict(
                                                   policy.to_dict()))
            status = reopened.confirmation_status(event_id, later(2))
            self.assertEqual(status["state"], CONFIRMATION_CONFIRMED)
            self.assertEqual(reopened.leases[lease.lease_id].status, "ACTIVE")
            store2.close()


if __name__ == "__main__":
    unittest.main()
