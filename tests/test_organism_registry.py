import unittest
from datetime import datetime, timedelta, timezone

from ncap_p0.organization import (
    Group, RegionFormationConfig, RegistryPolicy, OrganismRegistryReplica,
    build_region, gossip_round, registry_event_envelope,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def region(region_id, primary, competence, organism="organism-test"):
    group = Group(f"group-{region_id}", ["a", "b", "c"], primary, competence, {primary:3}, ["node"], .8, .8, "ACTIVE")
    return build_region(region_id, organism, [group], RegionFormationConfig(min_groups=1))


class OrganismRegistryTests(unittest.TestCase):
    def setUp(self):
        self.policy = RegistryPolicy(observer_quorum=2, failure_windows=3, recovery_windows=2,
                                     substitution_ttl_seconds=10, substitute_min_affinity=.40)
        self.replicas = [OrganismRegistryReplica(f"replica-{i}", "organism-test", self.policy) for i in range(3)]
        self.visual = region("region-vision", "vision", {"vision":.9, "spatial":.5, "logic":.2})
        self.spatial = region("region-spatial", "spatial", {"vision":.55, "spatial":.9, "logic":.3})
        for replica in self.replicas:
            for other in self.replicas:
                replica.trust_replica(other.replica_id, other.identity.public_key_bytes)

    def _confirm_last(self, author, confirmer, now):
        """Entrega o último evento crítico de ``author`` a ``confirmer`` e coleta o voto."""
        event = author.events[-1]
        envelope = registry_event_envelope(source=author.replica_id, organism_id=author.organism_id,
                                           event=event, identity=author.identity, now=now)
        confirmer.ingest_event_envelope(envelope, now)
        vote = confirmer.create_confirmation(event, author.replica_id, now)
        return author.ingest_confirmation(vote, now)

    def test_gossip_converges_versioned_map(self):
        self.replicas[0].publish_region(self.visual, NOW)
        self.replicas[1].publish_region(self.spatial, NOW)
        gossip_round(self.replicas, NOW)
        self.assertEqual({r.map_version() for r in self.replicas}, {self.replicas[0].map_version()})
        self.assertTrue(all(len(r.records) == 2 for r in self.replicas))

    def test_conflict_resolution_is_deterministic(self):
        for replica in self.replicas[:2]: replica.publish_region(self.visual, NOW)
        a = self.visual; b = region("region-vision", "vision", {"vision":.7, "spatial":.7})
        self.replicas[0].publish_region(a, NOW + timedelta(seconds=1))
        self.replicas[1].publish_region(b, NOW + timedelta(seconds=1))
        gossip_round(self.replicas, NOW + timedelta(seconds=2))
        self.assertEqual(len({r.records["region-vision"].digest for r in self.replicas}), 1)

    def _degrade(self):
        self.replicas[0].publish_region(self.visual, NOW)
        self.replicas[0].publish_region(self.spatial, NOW)
        gossip_round(self.replicas, NOW)
        for i in range(3):
            self.replicas[0].observe_region("region-vision", .2,.2,.2,.8,NOW+timedelta(seconds=i))
            self.replicas[1].observe_region("region-vision", .2,.2,.2,.8,NOW+timedelta(seconds=i))
        gossip_round(self.replicas, NOW+timedelta(seconds=3))
        return self.replicas[2].evaluate_health("region-vision", NOW+timedelta(seconds=4))

    def test_degradation_requires_quorum_and_consecutive_windows(self):
        state = self._degrade()
        self.assertEqual(state, "DEGRADED")
        self.assertEqual(self.replicas[2].records["region-vision"].region.state, "DEGRADED")

    def test_temporary_substitution_and_expiry(self):
        self._degrade()
        lease = self.replicas[2].create_substitution("region-vision", NOW+timedelta(seconds=4))
        self.assertIsNotNone(lease)
        # P0.8: sem quorum a concessão fica PENDING e a tranca impede o roteamento.
        self.assertEqual(self.replicas[2].leases[lease.lease_id].status, "PENDING")
        self.assertEqual(self.replicas[2].route_for("region-vision", NOW+timedelta(seconds=5)), [])
        # Quorum atingido: a tranca libera e o substituto passa a ser usado.
        self.assertTrue(self._confirm_last(self.replicas[2], self.replicas[1],
                                           NOW+timedelta(seconds=5)))
        self.assertEqual(self.replicas[2].leases[lease.lease_id].status, "ACTIVE")
        self.assertEqual(self.replicas[2].route_for("region-vision", NOW+timedelta(seconds=5)), ["region-spatial"])
        self.assertEqual(self.replicas[2].route_for("region-vision", NOW+timedelta(seconds=20)), [])
        self.assertEqual(self.replicas[2].leases[lease.lease_id].status, "EXPIRED")

    def test_recovery_revokes_substitution(self):
        self._degrade()
        lease = self.replicas[2].create_substitution("region-vision", NOW+timedelta(seconds=4))
        gossip_round(self.replicas, NOW+timedelta(seconds=5))
        for i in range(2):
            self.replicas[0].observe_region("region-vision", .9,.8,.8,.1,NOW+timedelta(seconds=6+i))
            self.replicas[1].observe_region("region-vision", .9,.8,.8,.1,NOW+timedelta(seconds=6+i))
        gossip_round(self.replicas, NOW+timedelta(seconds=8))
        state = self.replicas[2].evaluate_health("region-vision", NOW+timedelta(seconds=9))
        self.assertEqual(state, "ACTIVE")
        self.assertEqual(self.replicas[2].leases[lease.lease_id].status, "REVOKED")
        self.assertEqual(self.replicas[2].route_for("region-vision", NOW+timedelta(seconds=9)), ["region-vision"])

    def test_no_substitute_when_capability_is_insufficient(self):
        self.replicas[0].publish_region(self.visual, NOW)
        unrelated = region("region-audio", "audio", {"audio":.95, "vision":.05})
        self.replicas[0].publish_region(unrelated, NOW)
        gossip_round(self.replicas, NOW)
        for replica in self.replicas[:2]:
            for i in range(3): replica.observe_region("region-vision", .1,.1,.1,.9,NOW+timedelta(seconds=i))
        gossip_round(self.replicas, NOW+timedelta(seconds=3))
        self.replicas[2].evaluate_health("region-vision", NOW+timedelta(seconds=4))
        self.assertIsNone(self.replicas[2].create_substitution("region-vision", NOW+timedelta(seconds=4)))


if __name__ == "__main__": unittest.main()
