import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ncap_p0.organization import (
    LamportClock, OrganismRegistryReplica, ReplicaIdentity, SQLiteOrganismStore,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def trust_all(replicas):
    for receiver in replicas:
        for sender in replicas:
            receiver.trust_replica(sender.replica_id, sender.identity.public_key_bytes)


class IdentityTests(unittest.TestCase):
    def test_each_replica_has_distinct_identity_and_fingerprint(self):
        a = ReplicaIdentity.generate("replica-a")
        b = ReplicaIdentity.generate("replica-b")
        self.assertNotEqual(a.public_key_bytes, b.public_key_bytes)
        self.assertNotEqual(a.key_id, b.key_id)

    def test_persistent_identity_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.sqlite3"
            store = SQLiteOrganismStore(path)
            first = OrganismRegistryReplica("replica-a", "organism-test", store=store)
            public_key = first.identity.public_key_bytes
            key_id = first.identity.key_id
            store.close()
            store = SQLiteOrganismStore(path)
            second = OrganismRegistryReplica("replica-a", "organism-test", store=store)
            self.assertEqual(second.identity.public_key_bytes, public_key)
            self.assertEqual(second.identity.key_id, key_id)
            store.close()

    def test_untrusted_replica_event_is_rejected(self):
        a = OrganismRegistryReplica("replica-a", "organism-test")
        b = OrganismRegistryReplica("replica-b", "organism-test")
        event = a._event("REGION_DEGRADED", NOW, region_id="region-x")
        from ncap_p0.organization.event_envelope import registry_event_envelope
        envelope = registry_event_envelope(source=a.replica_id, organism_id=a.organism_id,
                                           event=event, identity=a.identity, now=NOW)
        with self.assertRaises(ValueError): b.ingest_event_envelope(envelope, NOW+timedelta(seconds=1))


class LogicalClockTests(unittest.TestCase):
    def test_lamport_clock_advances_on_local_and_remote_events(self):
        clock = LamportClock("a")
        self.assertEqual(clock.tick(), 1)
        self.assertEqual(clock.observe(7), 8)
        self.assertEqual(clock.tick(), 9)

    def test_received_event_advances_clock_beyond_remote_stamp(self):
        a = OrganismRegistryReplica("replica-a", "organism-test")
        b = OrganismRegistryReplica("replica-b", "organism-test")
        trust_all([a,b])
        event = a._event("REGION_DEGRADED", NOW, region_id="region-x")
        from ncap_p0.organization.event_envelope import registry_event_envelope
        envelope = registry_event_envelope(source=a.replica_id, organism_id=a.organism_id,
                                           event=event, identity=a.identity, now=NOW)
        b.ingest_event_envelope(envelope, NOW+timedelta(seconds=1))
        self.assertGreater(b.clock.value, event.logical_clock)


class DistributedConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.a = OrganismRegistryReplica("replica-a", "organism-test", confirmation_quorum=3)
        self.b = OrganismRegistryReplica("replica-b", "organism-test", confirmation_quorum=3)
        self.c = OrganismRegistryReplica("replica-c", "organism-test", confirmation_quorum=3)
        trust_all([self.a, self.b, self.c])
        self.event = self.a._event("REGION_DEGRADED", NOW, region_id="region-vision")
        from ncap_p0.organization.event_envelope import registry_event_envelope
        envelope = registry_event_envelope(source=self.a.replica_id, organism_id=self.a.organism_id,
                                           event=self.event, identity=self.a.identity, now=NOW)
        self.event_b = self.b.ingest_event_envelope(envelope, NOW+timedelta(seconds=1))
        self.event_c = self.c.ingest_event_envelope(envelope, NOW+timedelta(seconds=1))

    def test_quorum_requires_distinct_confirmers(self):
        initial = self.a.confirmation_status(self.event.event_id)
        self.assertEqual(initial["count"], 1)
        self.assertFalse(initial["confirmed"])
        confirmation_b = self.b.create_confirmation(self.event_b, "replica-a", NOW+timedelta(seconds=2))
        self.assertFalse(self.a.ingest_confirmation(confirmation_b, NOW+timedelta(seconds=3)))
        confirmation_c = self.c.create_confirmation(self.event_c, "replica-a", NOW+timedelta(seconds=2))
        self.assertTrue(self.a.ingest_confirmation(confirmation_c, NOW+timedelta(seconds=3)))
        self.assertEqual(self.a.confirmation_status(self.event.event_id)["confirmers"],
                         ["replica-a", "replica-b", "replica-c"])

    def test_duplicate_confirmation_does_not_count_twice(self):
        confirmation = self.b.create_confirmation(self.event_b, "replica-a", NOW+timedelta(seconds=2))
        self.a.ingest_confirmation(confirmation, NOW+timedelta(seconds=3))
        with self.assertRaises(ValueError):
            self.a.ingest_confirmation(confirmation, NOW+timedelta(seconds=3))
        self.assertEqual(self.a.confirmation_status(self.event.event_id)["count"], 2)

    def test_tampered_confirmation_is_rejected(self):
        confirmation = self.b.create_confirmation(self.event_b, "replica-a", NOW+timedelta(seconds=2))
        confirmation["payload"]["event_digest"] = "0" * 64
        with self.assertRaises(ValueError): self.a.ingest_confirmation(confirmation, NOW+timedelta(seconds=3))

    def test_confirmation_for_wrong_event_is_rejected(self):
        confirmation = self.b.create_confirmation(self.event_b, "replica-a", NOW+timedelta(seconds=2))
        confirmation["payload"]["event_id"] = "event-missing"
        confirmation = self.b.identity.sign_envelope({k:v for k,v in confirmation.items() if k != "auth"})
        with self.assertRaises(ValueError): self.a.ingest_confirmation(confirmation, NOW+timedelta(seconds=3))

    def test_non_critical_event_cannot_request_confirmation(self):
        event = self.a._event("REGION_OBSERVED", NOW, region_id="region-vision")
        with self.assertRaises(ValueError): self.b.create_confirmation(event, "replica-a", NOW)


if __name__ == "__main__": unittest.main()
