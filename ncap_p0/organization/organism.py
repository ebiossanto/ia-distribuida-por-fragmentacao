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
from .membership import (
    CONFIRMATION_CONFIRMED, CONFIRMATION_EXPIRED, CONFIRMATION_PENDING,
    CONFIRMATION_REJECTED, CONFIRMATION_STATES, CRITICAL_EVENT_TYPES,
    DECISION_CONFIRM, DECISION_REJECT, DECISIONS, STRUCTURAL_EVENT_TYPES,
    MembershipPolicy, decode_membership_policy_envelope, sign_membership_policy,
)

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


@dataclass
class PendingChange:
    """Mudança estrutural retida até que o quorum de confirmação seja atingido.

    Enquanto ``state == PENDING`` a mudança **não** tem efeito: a substituição não
    é usada para roteamento e regiões não são publicadas. É a tranca estrutural.
    """

    event_id: str
    kind: str
    payload: Dict[str, object]
    deadline: str
    created_at: str
    state: str = CONFIRMATION_PENDING
    applied: bool = False
    decided_at: str | None = None

    def row(self) -> dict:
        return {"event_id": self.event_id, "change_kind": self.kind, "payload": self.payload,
                "deadline": self.deadline, "state": self.state, "applied": self.applied,
                "created_at": self.created_at, "decided_at": self.decided_at}

    @classmethod
    def from_row(cls, row: dict) -> "PendingChange":
        return cls(event_id=row["event_id"], kind=row["change_kind"], payload=row["payload"],
                   deadline=row["deadline"], created_at=row["created_at"], state=row["state"],
                   applied=row.get("applied", False), decided_at=row.get("decided_at"))


class OrganismRegistryReplica:
    """Replicated, deterministic regional map. No replica is permanently authoritative."""

    def __init__(self, replica_id: str, organism_id: str,
                 policy: RegistryPolicy | None = None, *,
                 store: "SQLiteOrganismStore | None" = None,
                 key_id: str = "registry-lab-key",
                 secret: bytes = b"ncap-registry-laboratory-key",
                 trusted_keys: Dict[str, bytes] | None = None,
                 identity: ReplicaIdentity | None = None,
                 confirmation_quorum: int = 2,
                 membership: MembershipPolicy | None = None) -> None:
        self.replica_id = replica_id
        self.organism_id = organism_id
        self.policy = policy or RegistryPolicy()
        self.records: Dict[str, RegionRecord] = {}
        self.observations: Dict[str, Dict[str, List[RegionObservation]]] = {}
        self.leases: Dict[str, SubstitutionLease] = {}
        self.events: List[RegistryEvent] = []
        self._events_by_id: Dict[str, RegistryEvent] = {}
        self._sequence = 0
        self.store = store
        self.identity = identity or (self.store.load_or_create_identity(replica_id) if self.store else ReplicaIdentity.generate(replica_id))
        self.trusted_identities: Dict[str, bytes] = {replica_id: self.identity.public_key_bytes}
        if trusted_keys:
            self.trusted_identities.update(trusted_keys)
        self.membership = membership or MembershipPolicy(
            organism_id=organism_id, default_quorum=confirmation_quorum)
        self.membership.validate()
        # Política declarada é a raiz de confiança: suas chaves já são conhecidas.
        if self.membership.declared:
            self.trusted_identities.update(
                {pid: self.membership.public_key_of(pid)
                 for pid in self.membership.active_member_ids()})
        self.confirmation_quorum = self.membership.default_quorum
        self.clock = LamportClock(replica_id)
        self.confirmations: Dict[str, Set[str]] = {}
        self.rejections: Dict[str, Set[str]] = {}
        self.confirmation_envelopes: Dict[str, List[dict]] = {}
        self.pending_changes: Dict[str, PendingChange] = {}
        self._confirmation_states: Dict[str, str] = {}
        self._confirmation_deadlines: Dict[str, str] = {}
        self._confirmation_decisions: Dict[str, str] = {}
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
            self._events_by_id[event.event_id] = event
            self.clock.value = max(self.clock.value, event.logical_clock)
        for item in self.store.load_confirmations():
            self.confirmations.setdefault(item["event_id"], set()).add(item["confirmer_id"])
            self.confirmation_envelopes.setdefault(item["event_id"], []).append(item["envelope"])
            self.clock.value = max(self.clock.value, item["logical_clock"])
        for item in self.store.load_rejections():
            self.rejections.setdefault(item["event_id"], set()).add(item["confirmer_id"])
            self.clock.value = max(self.clock.value, item["logical_clock"])
        for event_id, row in self.store.load_confirmation_states().items():
            self._confirmation_states[event_id] = row["state"]
            self._confirmation_deadlines[event_id] = row["deadline"]
            if row["decided_at"]:
                self._confirmation_decisions[event_id] = row["decided_at"]
        for row in self.store.load_pending_changes():
            change = PendingChange.from_row(row)
            self.pending_changes[change.event_id] = change
        # Votos restaurados podem ter sido invalidados por uma revogação anterior.
        self._revalidate_states()

    def _revalidate_states(self) -> None:
        """Se uma decisão perdeu o apoio do quorum (votante revogado), volta a PENDING.

        O efeito já aplicado não é desfeito (é irreversible por natureza); o que se
        revoga é a *decisão*, para que o registro não afirme quorum que já não existe.
        """
        for event_id, state in list(self._confirmation_states.items()):
            if state not in {CONFIRMATION_CONFIRMED, CONFIRMATION_REJECTED}:
                continue
            event = self._events_by_id.get(event_id)
            if event is None or not event.critical:
                continue
            confirmers, rejecters = self._eligible_votes(event_id)
            quorum = self.membership.quorum_for(event.event_type)
            if len(confirmers) >= quorum or len(rejecters) >= quorum:
                continue
            self._confirmation_states[event_id] = CONFIRMATION_PENDING
            self._confirmation_decisions.pop(event_id, None)
            self._persist_state(event_id)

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
        # Votos vindos por gossip só contam se o membro ainda for elegível.
        self.confirmations = {event_id: set(self._eligible(voters))
                              for event_id, voters in snapshot.get("confirmations", {}).items()}
        self.rejections = {event_id: set(self._eligible(voters))
                           for event_id, voters in snapshot.get("rejections", {}).items()}

    def _eligible(self, replica_ids: Iterable[str]) -> List[str]:
        return [rid for rid in replica_ids if self.membership.is_eligible(rid)]

    def trust_replica(self, replica_id: str, public_key: bytes) -> None:
        self.trusted_identities[replica_id] = bytes(public_key)

    def _event(self, event_type: str, now: datetime, *, pending: dict | None = None,
               **details: object) -> RegistryEvent:
        event = RegistryEvent(event_type, _iso(now), self.replica_id, details,
                              logical_clock=self.clock.tick(),
                              critical=event_type in CRITICAL_EVENT_TYPES)
        self.events.append(event)
        self._events_by_id[event.event_id] = event
        confirmation_state: dict | None = None
        pending_row: dict | None = None
        if event.critical:
            # A autora conta como primeiro participante (P0.7).
            self.confirmations.setdefault(event.event_id, set()).add(self.replica_id)
            deadline = _iso(_parse(event.at) + timedelta(seconds=self.membership.confirmation_ttl_seconds))
            self._confirmation_deadlines[event.event_id] = deadline
            self._confirmation_states[event.event_id] = CONFIRMATION_PENDING
            if pending is not None and event_type in STRUCTURAL_EVENT_TYPES:
                change = PendingChange(event_id=event.event_id, kind=event_type,
                                       payload=dict(pending), deadline=deadline,
                                       created_at=event.at)
                self.pending_changes[event.event_id] = change
                pending_row = change.row()
            confirmation_state = self._state_row(event.event_id)
        if self.store is not None:
            envelope = registry_event_envelope(source=self.replica_id, organism_id=self.organism_id,
                                               event=event, identity=self.identity, now=now)
            self.store.commit_registry_change(snapshot=self.snapshot(), map_version=self.map_version(),
                                              event=asdict(event), envelope=envelope,
                                              confirmation_state=confirmation_state,
                                              pending_change=pending_row)
        return event

    def _state_row(self, event_id: str) -> dict:
        event = self._events_by_id.get(event_id)
        quorum = self.membership.quorum_for(event.event_type) if event else self.membership.default_quorum
        return {"event_id": event_id,
                "state": self._confirmation_states.get(event_id, CONFIRMATION_PENDING),
                "quorum": quorum,
                "deadline": self._confirmation_deadlines.get(event_id, ""),
                "decided_at": self._confirmation_decisions.get(event_id)}

    def _persist_state(self, event_id: str) -> None:
        if self.store is not None:
            self.store.save_confirmation_state(self._state_row(event_id))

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
            "rejections": {event_id: sorted(voters) for event_id, voters in self.rejections.items()},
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
            # P0.8: a concessão nasce PENDING e só vira ACTIVE com o quorum.
            status="PENDING",
        )
        self.leases[lease.lease_id] = lease
        self._event("SUBSTITUTION_CREATED", now,
                    pending={"kind": "SUBSTITUTION_CREATED", "lease_id": lease.lease_id},
                    lease_id=lease.lease_id, failed_region_id=failed_region_id,
                    substitutes=lease.substitute_region_ids, coverage=coverage)
        # Com quorum 1 a autora já satisfaz a exigência e a tranca libera na hora.
        self._sweep(now)
        return deepcopy(self.leases[lease.lease_id])

    def revoke_substitutions(self, failed_region_id: str, now: datetime | None = None,
                             reason: str = "administrative") -> int:
        now = now or utc_now()
        changed = 0
        for lease in self.leases.values():
            if lease.failed_region_id == failed_region_id and lease.status in {"ACTIVE", "PENDING"}:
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
        signer = message["auth"]["replica_id"]
        if not self.membership.is_eligible(signer):
            raise ValueError("event signed by non-member or revoked key")
        if message["message_id"] in self.received_event_ids:
            raise ValueError("duplicate registry event")
        self.received_event_ids.add(message["message_id"])
        event = RegistryEvent(**payload["event"])
        self.clock.observe(event.logical_clock)
        self.events.append(event)
        self._events_by_id[event.event_id] = event
        if event.critical:
            self._confirmation_deadlines.setdefault(
                event.event_id,
                _iso(_parse(event.at) + timedelta(seconds=self.membership.confirmation_ttl_seconds)))
            self._confirmation_states.setdefault(event.event_id, CONFIRMATION_PENDING)
            self._persist_state(event.event_id)
        return event

    # ------------------------------------------------------------------ governança

    def _eligible_votes(self, event_id: str) -> tuple[Set[str], Set[str]]:
        confirmers = {rid for rid in self.confirmations.get(event_id, set())
                      if self.membership.is_eligible(rid)}
        rejecters = {rid for rid in self.rejections.get(event_id, set())
                     if self.membership.is_eligible(rid)}
        return confirmers, rejecters

    def _evaluate_state(self, event_id: str, now: datetime | None = None) -> str:
        """Estado da confirmação. Decisões tomadas são finais (estado épegoso)."""
        stored = self._confirmation_states.get(event_id, CONFIRMATION_PENDING)
        if stored in {CONFIRMATION_CONFIRMED, CONFIRMATION_REJECTED, CONFIRMATION_EXPIRED}:
            return stored
        event = self._events_by_id.get(event_id)
        if event is None or not event.critical:
            return stored
        confirmers, rejecters = self._eligible_votes(event_id)
        quorum = self.membership.quorum_for(event.event_type)
        if len(confirmers) >= quorum:
            return CONFIRMATION_CONFIRMED
        if len(rejecters) >= quorum:
            return CONFIRMATION_REJECTED
        deadline = self._confirmation_deadlines.get(event_id)
        if now is not None and deadline and now.astimezone(timezone.utc) > _parse(deadline):
            return CONFIRMATION_EXPIRED
        return CONFIRMATION_PENDING

    def _record_state(self, event_id: str, state: str, now: datetime) -> None:
        self._confirmation_states[event_id] = state
        self._confirmation_decisions[event_id] = _iso(now)
        self._persist_state(event_id)

    def refresh_governance(self, now: datetime | None = None) -> None:
        """Aplica a tranca estrutural: publica o que foi confirmado, retem o resto."""
        self._sweep(now or utc_now())

    def _sweep(self, now: datetime) -> None:
        for event_id, change in list(self.pending_changes.items()):
            if change.state != CONFIRMATION_PENDING:
                continue
            state = self._evaluate_state(event_id, now)
            if state == CONFIRMATION_PENDING:
                continue
            change.state = state
            change.decided_at = _iso(now)
            change.applied = self._apply_change(change, now) if state == CONFIRMATION_CONFIRMED else False
            if state != CONFIRMATION_CONFIRMED and change.kind == "SUBSTITUTION_CREATED":
                # Sem quorum a concessão morre como PENDING e jamais é usada.
                lease = self.leases.get(str((change.payload or {}).get("lease_id", "")))
                if lease is not None and lease.status == "PENDING":
                    lease.status = state
                    lease.reason = "quorum_not_reached"
            if self.store is not None:
                self.store.save_pending_change(change.row())
            self._record_state(event_id, state, now)
            if state == CONFIRMATION_CONFIRMED:
                kind = "STRUCTURE_APPLIED" if change.applied else "STRUCTURE_SKIPPED"
                self._event(kind, now, event_id=event_id, change=change.kind,
                            applied=change.applied)
            else:
                self._event(f"CONFIRMATION_{state}", now, event_id=event_id, change=change.kind)

    def _apply_change(self, change: PendingChange, now: datetime) -> bool:
        payload = change.payload or {}
        if change.kind == "SUBSTITUTION_CREATED":
            lease = self.leases.get(str(payload.get("lease_id", "")))
            if lease is None or lease.status != "PENDING":
                return False
            lease.status = "ACTIVE"
            lease.reason = "confirmed_structural_change"
            return True
        if change.kind in {"REGION_SPLIT", "REGION_MERGE"}:
            sources = [str(x) for x in payload.get("source_region_ids", [])]
            if not sources or any(sid not in self.records for sid in sources):
                return False
            if payload.get("retire_sources"):
                for sid in sources:
                    retiring = deepcopy(self.records[sid].region)
                    retiring.state = "RETIRED"
                    self.publish_region(retiring, now)
            for raw in payload.get("regions", []):
                region = Region(**raw)
                if region.organism_id != self.organism_id:
                    return False
                self.publish_region(region, now)
            return True
        return False

    def create_confirmation(self, event: RegistryEvent, destination: str,
                            now: datetime | None = None,
                            decision: str = DECISION_CONFIRM) -> dict:
        now = now or utc_now()
        if not event.critical:
            raise ValueError("only critical events require distributed confirmation")
        if decision not in DECISIONS:
            raise ValueError(f"unsupported decision: {decision}")
        if not self.membership.is_eligible(self.replica_id):
            raise ValueError("replica is not an active member and cannot vote")
        if self._evaluate_state(event.event_id, now) != CONFIRMATION_PENDING:
            raise ValueError("confirmation window is closed")
        logical_clock = self.clock.tick()
        return registry_confirmation_envelope(
            source=self.replica_id, destination=destination, organism_id=self.organism_id,
            event_id=event.event_id, event_digest=event.digest, logical_clock=logical_clock,
            identity=self.identity, now=now, decision=decision,
        )

    def ingest_confirmation(self, message: dict, now: datetime | None = None) -> bool:
        """Recebe um voto assinado. Retorna True somente quando o quorum de CONFIRM se atinge."""
        now = now or utc_now()
        payload = validate_registry_confirmation_envelope(message, self.trusted_identities, now)
        if payload["organism_id"] != self.organism_id:
            raise ValueError("confirmation belongs to another organism")
        event = self._events_by_id.get(payload["event_id"])
        if event is None or event.digest != payload["event_digest"] or not event.critical:
            raise ValueError("confirmation does not match a critical event")
        confirmer = payload["confirmer_id"]
        if not self.membership.is_eligible(confirmer):
            raise ValueError("confirmation from non-member or revoked key")
        state = self._evaluate_state(event.event_id, now)
        if state != CONFIRMATION_PENDING:
            raise ValueError(f"confirmation window closed: {state}")
        reject = payload["decision"] == DECISION_REJECT
        bucket = self.rejections if reject else self.confirmations
        opposite = self.confirmations if reject else self.rejections
        voters = bucket.setdefault(event.event_id, set())
        if confirmer in voters:
            raise ValueError("duplicate confirmer")
        if confirmer in opposite.get(event.event_id, set()):
            raise ValueError("confirmer already voted differently")
        self.clock.observe(int(payload["logical_clock"]))
        voters.add(confirmer)
        self.confirmation_envelopes.setdefault(event.event_id, []).append(message)
        new_state = self._evaluate_state(event.event_id, now)
        if new_state != CONFIRMATION_PENDING:
            self._confirmation_states[event.event_id] = new_state
            self._confirmation_decisions[event.event_id] = _iso(now)
        if self.store is not None:
            self.store.save_confirmation_with_state(
                event.event_id, confirmer, int(payload["logical_clock"]), message,
                self._state_row(event.event_id), rejection=reject)
        if new_state == CONFIRMATION_PENDING:
            return False
        # Quorum atingido: libera (ou rejeita) a mudança estrutural retida.
        self._sweep(now)
        return new_state == CONFIRMATION_CONFIRMED

    def confirmation_status(self, event_id: str, now: datetime | None = None) -> dict:
        if now is not None:
            self._sweep(now)
        event = self._events_by_id.get(event_id)
        quorum = (self.membership.quorum_for(event.event_type) if event
                  else self.membership.default_quorum)
        confirmers, rejecters = self._eligible_votes(event_id)
        state = self._evaluate_state(event_id, now)
        return {"event_id": event_id, "confirmers": sorted(confirmers),
                "rejections": sorted(rejecters), "count": len(confirmers),
                "quorum": quorum, "confirmed": state == CONFIRMATION_CONFIRMED,
                "state": state, "deadline": self._confirmation_deadlines.get(event_id, ""),
                "decided_at": self._confirmation_decisions.get(event_id)}

    def set_membership(self, signed_policy: dict, now: datetime | None = None) -> MembershipPolicy:
        """Adota uma nova política de membros assinada por um membro ativo."""
        now = now or utc_now()
        signer, policy = decode_membership_policy_envelope(
            signed_policy, self.trusted_identities,
            organism_id=self.organism_id, previous_digest=self.membership.digest())
        if not self.membership.is_eligible(signer):
            raise ValueError("membership change must be signed by an active member")
        if policy.organism_id != self.organism_id:
            raise ValueError("membership policy belongs to another organism")
        self.membership = policy
        self.confirmation_quorum = policy.default_quorum
        if policy.declared:
            # A política é a raiz de confiança: adiciona chaves novas, nunca remove.
            # Chave revogada continua verificável, mas deixa de ser *elegível*.
            for pid in policy.active_member_ids():
                self.trusted_identities.setdefault(pid, policy.public_key_of(pid))
        # Votos de quem saiu da política deixam de contar a partir de agora.
        for event_id, voters in list(self.confirmations.items()):
            self.confirmations[event_id] = {v for v in voters if policy.is_eligible(v)}
        for event_id, voters in list(self.rejections.items()):
            self.rejections[event_id] = {v for v in voters if policy.is_eligible(v)}
        self._revalidate_states()
        self._event("MEMBERSHIP_CHANGED", now, version=policy.version, digest=policy.digest(),
                    signer=signer, members=policy.active_member_ids(),
                    revoked=sorted(r for r, m in policy.members.items() if m.status != "ACTIVE"))
        self._sweep(now)
        return policy

    # ------------------------------------------------- mudanças estruturais retidas

    def propose_split(self, region_id: str, resulting_regions: List[Region],
                      now: datetime | None = None, reason: str = "persistent_domain_bimodality",
                      metrics: Dict[str, float] | None = None) -> RegistryEvent:
        """Propõe a divisão de uma região. Nada é publicado antes do quorum."""
        now = now or utc_now()
        if region_id not in self.records:
            raise KeyError(region_id)
        regions = [deepcopy(r) for r in resulting_regions]
        if not regions:
            raise ValueError("split requires at least one resulting region")
        for region in regions:
            if region.organism_id != self.organism_id:
                raise ValueError("region belongs to another organism")
            region.validate()
        payload = {"kind": "REGION_SPLIT", "source_region_ids": [region_id],
                   "regions": [r.to_dict() for r in regions], "retire_sources": True}
        event = self._event("REGION_SPLIT", now, pending=payload,
                            source_region_ids=[region_id],
                            result_region_ids=[r.region_id for r in regions],
                            reason=reason, metrics=metrics or {})
        self._sweep(now)
        return event

    def propose_merge(self, source_region_ids: List[str], merged_region: Region,
                      now: datetime | None = None, reason: str = "high_functional_affinity",
                      metrics: Dict[str, float] | None = None) -> RegistryEvent:
        """Propõe a fusão de regiões. Nada é publicado antes do quorum."""
        now = now or utc_now()
        sources = list(source_region_ids)
        if len(sources) < 2:
            raise ValueError("merge requires at least two source regions")
        for sid in sources:
            if sid not in self.records:
                raise KeyError(sid)
        merged = deepcopy(merged_region)
        if merged.organism_id != self.organism_id:
            raise ValueError("region belongs to another organism")
        merged.validate()
        payload = {"kind": "REGION_MERGE", "source_region_ids": sources,
                   "regions": [merged.to_dict()], "retire_sources": True}
        event = self._event("REGION_MERGE", now, pending=payload,
                            source_region_ids=sources,
                            result_region_ids=[merged.region_id],
                            reason=reason, metrics=metrics or {})
        self._sweep(now)
        return event

    def route_for(self, region_id: str, now: datetime | None = None) -> List[str]:
        now = now or utc_now()
        # Libera primeiro o que já foi confirmado; só depois avalia roteamento.
        self._sweep(now)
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
