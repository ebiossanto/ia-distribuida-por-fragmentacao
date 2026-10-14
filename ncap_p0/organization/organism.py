from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Dict, Iterable, List, Optional, Set, TYPE_CHECKING
from uuid import uuid4

from .models import Region, clamp01
from .regions import region_affinity
from .event_envelope import (registry_event_envelope, validate_registry_event_envelope,
    registry_confirmation_envelope, validate_registry_confirmation_envelope)
from .identity import ReplicaIdentity
from .logical_clock import LamportClock

if TYPE_CHECKING:
    from .persistence import SQLiteOrganismStore


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _digest(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass
class RegistryPolicy:
    availability_threshold: float = 0.45
    redundancy_threshold: float = 0.35
    stability_threshold: float = 0.45
    failure_windows: int = 3
    recovery_windows: int = 2
    observer_quorum: int = 2
    substitute_min_competence: float = 0.35
    substitute_min_affinity: float = 0.45
    substitution_ttl_seconds: int = 30
    maximum_substitution_load: float = 0.35


@dataclass
class RegionObservation:
    region_id: str
    observer_id: str
    observed_at: str
    sequence: int
    availability: float
    redundancy: float
    stability: float
    error_rate: float

    def __post_init__(self) -> None:
        for name in ("availability", "redundancy", "stability", "error_rate"):
            setattr(self, name, clamp01(getattr(self, name)))

    def unhealthy(self, policy: RegistryPolicy) -> bool:
        return (
            self.availability < policy.availability_threshold
            or self.redundancy < policy.redundancy_threshold
            or self.stability < policy.stability_threshold
        )


@dataclass
class RegionRecord:
    region: Region
    revision: int
    updated_at: str
    author_replica: str
    previous_digest: str | None
    digest: str = ""

    def __post_init__(self) -> None:
        if not self.digest:
            self.digest = self.compute_digest()

    def compute_digest(self) -> str:
        return _digest({
            "region": self.region.to_dict(),
            "revision": self.revision,
            "updated_at": self.updated_at,
            "author_replica": self.author_replica,
            "previous_digest": self.previous_digest,
        })

    def validate(self) -> None:
        self.region.validate()
        if self.revision < 1:
            raise ValueError("record revision must be positive")
        if self.digest != self.compute_digest():
            raise ValueError("invalid region record digest")


@dataclass
class SubstitutionLease:
    lease_id: str
    failed_region_id: str
    substitute_region_ids: List[str]
    covered_domains: Dict[str, float]
    issued_at: str
    expires_at: str
    issued_by: str
    status: str = "ACTIVE"
    reason: str = "degraded_region"

    def active(self, now: datetime) -> bool:
        return self.status == "ACTIVE" and _parse(self.expires_at) > now


@dataclass
class RegistryEvent:
    event_type: str
    at: str
    replica_id: str
    details: Dict[str, object]
    event_id: str = ""
    logical_clock: int = 0
    digest: str = ""
    critical: bool = False

    def __post_init__(self) -> None:
        if not self.event_id:
            self.event_id = f"event-{uuid4()}"
        if not self.digest:
            self.digest = _digest({"event_id": self.event_id, "event_type": self.event_type,
                                   "at": self.at, "replica_id": self.replica_id,
                                   "details": self.details, "logical_clock": self.logical_clock,
                                   "critical": self.critical})


class OrganismRegistryReplica:
    """Replicated, deterministic regional map. No replica is permanently authoritative."""

    def __init__(self, replica_id: str, organism_id: str,
                 policy: RegistryPolicy | None = None, *,
                 store: "SQLiteOrganismStore | None" = None,
                 key_id: str = "registry-lab-key",
                 secret: bytes = b"ncap-registry-laboratory-key",
                 trusted_keys: Dict[str, bytes] | None = None,
                 identity: ReplicaIdentity | None = None,
                 confirmation_quorum: int = 2) -> None:
        self.replica_id = replica_id
        self.organism_id = organism_id
        self.policy = policy or RegistryPolicy()
        self.records: Dict[str, RegionRecord] = {}
        self.observations: Dict[str, Dict[str, List[RegionObservation]]] = {}
        self.leases: Dict[str, SubstitutionLease] = {}
        self.events: List[RegistryEvent] = []
        self._sequence = 0
        self.store = store
        self.identity = identity or (self.store.load_or_create_identity(replica_id) if self.store else ReplicaIdentity.generate(replica_id))
        self.trusted_identities: Dict[str, bytes] = {replica_id: self.identity.public_key_bytes}
        if trusted_keys:
            self.trusted_identities.update(trusted_keys)
        self.clock = LamportClock(replica_id)
        self.confirmation_quorum = confirmation_quorum
        self.confirmations: Dict[str, Set[str]] = {}
        self.confirmation_envelopes: Dict[str, List[dict]] = {}
        self.received_event_ids: Set[str] = set()
        if self.store is not None:
            self._restore_local()

    def _restore_local(self) -> None:
        snapshot = self.store.load_snapshot()
        if snapshot:
            self._restore_snapshot(snapshot)
        for raw in self.store.load_events():
            event = RegistryEvent(**raw)
            self.events.append(event)
            self.clock.value = max(self.clock.value, event.logical_clock)
        for item in self.store.load_confirmations():
            self.confirmations.setdefault(item["event_id"], set()).add(item["confirmer_id"])
            self.confirmation_envelopes.setdefault(item["event_id"], []).append(item["envelope"])
            self.clock.value = max(self.clock.value, item["logical_clock"])

    def _restore_snapshot(self, snapshot: dict) -> None:
        if snapshot.get("organism_id") != self.organism_id or snapshot.get("replica_id") != self.replica_id:
            raise ValueError("persistent store identity mismatch")
        self.records.clear(); self.observations.clear(); self.leases.clear()
        self.clock.value = int(snapshot.get("logical_clock", self.clock.value))
        for item in snapshot.get("records", []):
            region = Region(**item["region"])
            record = RegionRecord(region, item["revision"], item["updated_at"], item["author_replica"], item.get("previous_digest"), item["digest"])
            record.validate(); self.records[region.region_id] = record
        for rid, observers in snapshot.get("observations", {}).items():
            self.observations[rid] = {oid: [RegionObservation(**raw) for raw in rows] for oid, rows in observers.items()}
        for raw in snapshot.get("leases", []):
            lease = SubstitutionLease(**raw); self.leases[lease.lease_id] = lease
        self.confirmations = {event_id: set(voters) for event_id, voters in snapshot.get("confirmations", {}).items()}

    def trust_replica(self, replica_id: str, public_key: bytes) -> None:
        self.trusted_identities[replica_id] = bytes(public_key)

    def _event(self, event_type: str, now: datetime, **details: object) -> RegistryEvent:
        critical_types = {"REGION_DEGRADED", "REGION_RECOVERED", "SUBSTITUTION_CREATED",
                          "SUBSTITUTION_REVOKED", "REGION_SPLIT", "REGION_MERGE"}
        event = RegistryEvent(event_type, _iso(now), self.replica_id, details,
                              logical_clock=self.clock.tick(), critical=event_type in critical_types)
        self.events.append(event)
        if event.critical:
            self.confirmations.setdefault(event.event_id, set()).add(self.replica_id)
        if self.store is not None:
            envelope = registry_event_envelope(source=self.replica_id, organism_id=self.organism_id,
                                               event=event, identity=self.identity, now=now)
            self.store.commit_registry_change(snapshot=self.snapshot(), map_version=self.map_version(),
                                              event=asdict(event), envelope=envelope)
        return event

    def publish_region(self, region: Region, now: datetime | None = None) -> RegionRecord:
        now = now or utc_now()
        if region.organism_id != self.organism_id:
            raise ValueError("region belongs to another organism")
        region.validate()
        previous = self.records.get(region.region_id)
        record = RegionRecord(
            region=deepcopy(region),
            revision=(previous.revision + 1 if previous else 1),
            updated_at=_iso(now),
            author_replica=self.replica_id,
            previous_digest=(previous.digest if previous else None),
        )
        self.records[region.region_id] = record
        self._event("REGION_PUBLISHED", now, region_id=region.region_id, revision=record.revision)
        return deepcopy(record)

    @staticmethod
    def _record_order(record: RegionRecord) -> tuple:
        return (record.revision, record.updated_at, record.digest, record.author_replica)

    def merge_snapshot(self, snapshot: dict, now: datetime | None = None) -> int:
        now = now or utc_now()
        if snapshot.get("organism_id") != self.organism_id:
            raise ValueError("snapshot belongs to another organism")
        changed = 0
        for item in snapshot.get("records", []):
            region = Region(**item["region"])
            incoming = RegionRecord(region=region, revision=item["revision"], updated_at=item["updated_at"],
                                    author_replica=item["author_replica"], previous_digest=item.get("previous_digest"),
                                    digest=item["digest"])
            incoming.validate()
            current = self.records.get(region.region_id)
            if current is None or self._record_order(incoming) > self._record_order(current):
                self.records[region.region_id] = incoming
                changed += 1
        for raw in snapshot.get("leases", []):
            lease = SubstitutionLease(**raw)
            current = self.leases.get(lease.lease_id)
            if current is None or (lease.expires_at, lease.status) > (current.expires_at, current.status):
                self.leases[lease.lease_id] = lease
                changed += 1
        for region_id, by_observer in snapshot.get("observations", {}).items():
            target = self.observations.setdefault(region_id, {})
            for observer_id, raw_items in by_observer.items():
                incoming_items = [RegionObservation(**raw) for raw in raw_items]
                existing = {o.sequence: o for o in target.get(observer_id, [])}
                for obs in incoming_items:
                    existing[obs.sequence] = obs
                target[observer_id] = sorted(existing.values(), key=lambda o: o.sequence)[-self.policy.failure_windows:]
        if changed:
            self._event("SNAPSHOT_MERGED", now, changed=changed, source=snapshot.get("replica_id"))
        return changed

    def snapshot(self) -> dict:
        return {
            "organism_id": self.organism_id,
            "replica_id": self.replica_id,
            "records": [
                {"region": r.region.to_dict(), "revision": r.revision, "updated_at": r.updated_at,
                 "author_replica": r.author_replica, "previous_digest": r.previous_digest, "digest": r.digest}
                for r in sorted(self.records.values(), key=lambda x: x.region.region_id)
            ],
            "observations": {
                rid: {oid: [asdict(o) for o in items] for oid, items in observers.items()}
                for rid, observers in self.observations.items()
            },
            "leases": [asdict(x) for x in sorted(self.leases.values(), key=lambda x: x.lease_id)],
            "logical_clock": self.clock.value,
            "confirmations": {event_id: sorted(voters) for event_id, voters in self.confirmations.items()},
        }

    def map_version(self) -> str:
        return _digest([(r.region.region_id, r.revision, r.digest) for r in sorted(self.records.values(), key=lambda x: x.region.region_id)])

    def observe_region(self, region_id: str, availability: float, redundancy: float,
                       stability: float, error_rate: float, now: datetime | None = None) -> RegionObservation:
        now = now or utc_now()
        if region_id not in self.records:
            raise KeyError(region_id)
        self._sequence += 1
        observation = RegionObservation(region_id, self.replica_id, _iso(now), self._sequence,
                                        availability, redundancy, stability, error_rate)
        series = self.observations.setdefault(region_id, {}).setdefault(self.replica_id, [])
        series.append(observation)
        del series[:-self.policy.failure_windows]
        self._event("REGION_OBSERVED", now, region_id=region_id, sequence=observation.sequence, availability=observation.availability, redundancy=observation.redundancy, stability=observation.stability, error_rate=observation.error_rate)
        return observation

    def _observer_votes(self, region_id: str, unhealthy: bool) -> Set[str]:
        votes: Set[str] = set()
        for observer, entries in self.observations.get(region_id, {}).items():
            if len(entries) < (self.policy.failure_windows if unhealthy else self.policy.recovery_windows):
                continue
            window = entries[-(self.policy.failure_windows if unhealthy else self.policy.recovery_windows):]
            predicate = all(x.unhealthy(self.policy) for x in window) if unhealthy else all(not x.unhealthy(self.policy) for x in window)
            if predicate:
                votes.add(observer)
        return votes

    def evaluate_health(self, region_id: str, now: datetime | None = None) -> str:
        now = now or utc_now()
        record = self.records[region_id]
        region = deepcopy(record.region)
        unhealthy_votes = self._observer_votes(region_id, True)
        healthy_votes = self._observer_votes(region_id, False)
        if len(unhealthy_votes) >= self.policy.observer_quorum and region.state != "DEGRADED":
            region.state = "DEGRADED"
            self.publish_region(region, now)
            self._event("REGION_DEGRADED", now, region_id=region_id, observers=sorted(unhealthy_votes))
            return "DEGRADED"
        if len(healthy_votes) >= self.policy.observer_quorum and region.state == "DEGRADED":
            region.state = "ACTIVE"
            self.publish_region(region, now)
            self._event("REGION_RECOVERED", now, region_id=region_id, observers=sorted(healthy_votes))
            self.revoke_substitutions(region_id, now, "source_region_recovered")
            return "ACTIVE"
        return region.state

    def _candidate_score(self, failed: Region, candidate: Region) -> float:
        if candidate.region_id == failed.region_id or candidate.state not in {"ACTIVE", "ADAPTING"}:
            return 0.0
        primary = candidate.competence.get(failed.primary_domain, 0.0)
        affinity = region_affinity(failed, candidate)
        availability = candidate.health.get("availability", 0.0)
        return clamp01(0.50 * primary + 0.30 * affinity + 0.20 * availability)

    def create_substitution(self, failed_region_id: str, now: datetime | None = None) -> SubstitutionLease | None:
        now = now or utc_now()
        failed_record = self.records[failed_region_id]
        failed = failed_record.region
        if failed.state != "DEGRADED":
            return None
        candidates = []
        for record in self.records.values():
            candidate = record.region
            score = self._candidate_score(failed, candidate)
            if (candidate.region_id != failed.region_id
                    and candidate.state in {"ACTIVE", "ADAPTING"}
                    and candidate.competence.get(failed.primary_domain, 0.0) >= self.policy.substitute_min_competence
                    and region_affinity(failed, candidate) >= self.policy.substitute_min_affinity):
                candidates.append((score, candidate))
        if not candidates:
            self._event("SUBSTITUTION_UNAVAILABLE", now, region_id=failed_region_id)
            return None
        candidates.sort(key=lambda item: (-item[0], item[1].region_id))
        selected = candidates[:2]
        coverage = {failed.primary_domain: max(c.competence.get(failed.primary_domain, 0.0) for _, c in selected)}
        for domain in failed.secondary_domains:
            coverage[domain] = max(c.competence.get(domain, 0.0) for _, c in selected)
        lease = SubstitutionLease(
            lease_id=f"lease-{uuid4()}",
            failed_region_id=failed_region_id,
            substitute_region_ids=[c.region_id for _, c in selected],
            covered_domains=coverage,
            issued_at=_iso(now),
            expires_at=_iso(now + timedelta(seconds=self.policy.substitution_ttl_seconds)),
            issued_by=self.replica_id,
        )
        self.leases[lease.lease_id] = lease
        self._event("SUBSTITUTION_CREATED", now, lease_id=lease.lease_id, failed_region_id=failed_region_id,
                    substitutes=lease.substitute_region_ids, coverage=coverage)
        return deepcopy(lease)

    def revoke_substitutions(self, failed_region_id: str, now: datetime | None = None,
                             reason: str = "administrative") -> int:
        now = now or utc_now()
        changed = 0
        for lease in self.leases.values():
            if lease.failed_region_id == failed_region_id and lease.status == "ACTIVE":
                lease.status = "REVOKED"
                lease.reason = reason
                changed += 1
                self._event("SUBSTITUTION_REVOKED", now, lease_id=lease.lease_id, reason=reason)
        return changed

    def expire_leases(self, now: datetime | None = None) -> int:
        now = now or utc_now()
        changed = 0
        for lease in self.leases.values():
            if lease.status == "ACTIVE" and not lease.active(now):
                lease.status = "EXPIRED"
                changed += 1
                self._event("SUBSTITUTION_EXPIRED", now, lease_id=lease.lease_id)
        return changed

    def pending_event_envelopes(self, limit: int = 100) -> List[dict]:
        if self.store is None:
            return []
        return self.store.pending_envelopes(limit)

    def acknowledge_event_envelope(self, message_id: str) -> None:
        if self.store is not None:
            self.store.mark_delivered(message_id)

    def ingest_event_envelope(self, message: dict, now: datetime | None = None) -> RegistryEvent:
        now = now or utc_now()
        payload = validate_registry_event_envelope(message, self.trusted_identities, now)
        if payload["organism_id"] != self.organism_id:
            raise ValueError("event belongs to another organism")
        if message["message_id"] in self.received_event_ids:
            raise ValueError("duplicate registry event")
        self.received_event_ids.add(message["message_id"])
        event = RegistryEvent(**payload["event"])
        self.clock.observe(event.logical_clock)
        self.events.append(event)
        return event

    def create_confirmation(self, event: RegistryEvent, destination: str,
                            now: datetime | None = None) -> dict:
        now = now or utc_now()
        if not event.critical:
            raise ValueError("only critical events require distributed confirmation")
        logical_clock = self.clock.tick()
        return registry_confirmation_envelope(
            source=self.replica_id, destination=destination, organism_id=self.organism_id,
            event_id=event.event_id, event_digest=event.digest, logical_clock=logical_clock,
            identity=self.identity, now=now,
        )

    def ingest_confirmation(self, message: dict, now: datetime | None = None) -> bool:
        now = now or utc_now()
        payload = validate_registry_confirmation_envelope(message, self.trusted_identities, now)
        if payload["organism_id"] != self.organism_id:
            raise ValueError("confirmation belongs to another organism")
        event = next((e for e in self.events if e.event_id == payload["event_id"]), None)
        if event is None or event.digest != payload["event_digest"] or not event.critical:
            raise ValueError("confirmation does not match a critical event")
        confirmer = payload["confirmer_id"]
        voters = self.confirmations.setdefault(event.event_id, set())
        if confirmer in voters:
            raise ValueError("duplicate confirmer")
        self.clock.observe(int(payload["logical_clock"]))
        voters.add(confirmer)
        self.confirmation_envelopes.setdefault(event.event_id, []).append(message)
        if self.store is not None:
            self.store.save_confirmation(event.event_id, confirmer, int(payload["logical_clock"]), message)
        return len(voters) >= self.confirmation_quorum

    def confirmation_status(self, event_id: str) -> dict:
        voters = sorted(self.confirmations.get(event_id, set()))
        return {"event_id": event_id, "confirmers": voters, "count": len(voters),
                "quorum": self.confirmation_quorum,
                "confirmed": len(voters) >= self.confirmation_quorum}

    def route_for(self, region_id: str, now: datetime | None = None) -> List[str]:
        now = now or utc_now()
        self.expire_leases(now)
        region = self.records[region_id].region
        if region.state != "DEGRADED":
            return [region_id]
        active = [lease for lease in self.leases.values() if lease.failed_region_id == region_id and lease.active(now)]
        if not active:
            return []
        best = max(active, key=lambda x: (x.expires_at, x.lease_id))
        return list(best.substitute_region_ids)


def gossip_round(replicas: Iterable[OrganismRegistryReplica], now: datetime | None = None) -> int:
    """All-to-all laboratory gossip. Each replica remains independently usable."""
    now = now or utc_now()
    replicas = list(replicas)
    snapshots = [r.snapshot() for r in replicas]
    changes = 0
    for receiver in replicas:
        for snapshot in snapshots:
            if snapshot["replica_id"] != receiver.replica_id:
                changes += receiver.merge_snapshot(snapshot, now)
    return changes
