import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ncap_p0.organization import (
    Group, OrganismRegistryReplica, RegionFormationConfig, SQLiteOrganismStore,
    build_region,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def make_region():
    g = Group("group-v", ["a","b","c"], "vision", {"vision":.9,"spatial":.4}, {"vision":3}, ["node"], .8,.8,"ACTIVE")
    return build_region("region-vision", "organism-test", [g], RegionFormationConfig(min_groups=1))


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "registry.sqlite3"

    def tearDown(self): self.tmp.cleanup()

    def test_restart_restores_state_events_and_observations(self):
        store = SQLiteOrganismStore(self.path)
        registry = OrganismRegistryReplica("replica-a", "organism-test", store=store)
        registry.publish_region(make_region(), NOW)
        registry.observe_region("region-vision", .8,.7,.9,.1,NOW+timedelta(seconds=1))
        version = registry.map_version(); store.close()
        reopened = SQLiteOrganismStore(self.path)
        restored = OrganismRegistryReplica("replica-a", "organism-test", store=reopened)
        self.assertEqual(restored.map_version(), version)
        self.assertIn("region-vision", restored.records)
        self.assertEqual(len(restored.observations["region-vision"]["replica-a"]), 1)
        self.assertGreaterEqual(len(restored.events), 2)
        reopened.close()

    def test_state_event_and_outbox_are_atomic(self):
        store = SQLiteOrganismStore(self.path)
        registry = OrganismRegistryReplica("replica-a", "organism-test", store=store)
        registry.publish_region(make_region(), NOW)
        counts = store.counts()
        self.assertEqual(counts["events"], 1)
        self.assertEqual(counts["outbox_pending"], 1)
        envelope = registry.pending_event_envelopes()[0]
        registry.acknowledge_event_envelope(envelope["message_id"])
        self.assertEqual(store.counts()["outbox_pending"], 0)
        store.close()

    def test_transaction_rolls_back_all_parts(self):
        store = SQLiteOrganismStore(self.path)
        snapshot = {"organism_id":"organism-test","replica_id":"replica-a","records":[],"observations":{},"leases":[]}
        event = {"event_type":"X","at":"2026-01-01T00:00:00Z","replica_id":"replica-a","details":{}}
        invalid_envelope = {"message_id":None,"created_at":"2026-01-01T00:00:00Z"}
        with self.assertRaises(Exception):
            store.commit_registry_change(snapshot=snapshot,map_version="x",event=event,envelope=invalid_envelope)
        self.assertIsNone(store.load_snapshot())
        self.assertEqual(store.counts(), {"events":0,"outbox_pending":0})
        store.close()


class EventEnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "registry.sqlite3"

    def tearDown(self): self.tmp.cleanup()

    def test_signed_event_round_trip_and_tamper_rejection(self):
        source_store = SQLiteOrganismStore(self.path)
        source = OrganismRegistryReplica("replica-a", "organism-test", store=source_store)
        source.publish_region(make_region(), NOW)
        envelope = source.pending_event_envelopes()[0]
        target = OrganismRegistryReplica("replica-b", "organism-test")
        target.trust_replica("replica-a", source.identity.public_key_bytes)
        event = target.ingest_event_envelope(envelope, NOW+timedelta(seconds=1))
        self.assertEqual(event.event_type, "REGION_PUBLISHED")
        envelope["payload"]["event"]["event_type"] = "TAMPERED"
        with self.assertRaises(ValueError): target.ingest_event_envelope(envelope, NOW+timedelta(seconds=2))
        source_store.close()

    def test_duplicate_event_is_rejected(self):
        store = SQLiteOrganismStore(self.path)
        source = OrganismRegistryReplica("replica-a", "organism-test", store=store)
        source.publish_region(make_region(), NOW)
        envelope = source.pending_event_envelopes()[0]
        target = OrganismRegistryReplica("replica-b", "organism-test")
        target.trust_replica("replica-a", source.identity.public_key_bytes)
        target.ingest_event_envelope(envelope, NOW+timedelta(seconds=1))
        with self.assertRaises(ValueError): target.ingest_event_envelope(envelope, NOW+timedelta(seconds=1))
        store.close()


if __name__ == "__main__": unittest.main()
