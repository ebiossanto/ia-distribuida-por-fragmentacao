from __future__ import annotations

import base64
import json
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Set
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .identity import ReplicaIdentity


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _member_fingerprint(member: MemberRecord) -> dict:
    """JSON-safe view of a member: every field a signature must cover."""
    value = asdict(member)
    value["public_key"] = member.public_key.hex()
    value["previous_public_key"] = (
        member.previous_public_key.hex() if member.previous_public_key else None
    )
    return value


@dataclass
class MemberRecord:
    member_id: str
    region_id: str
    public_key: bytes
    key_id: str
    roles: List[str] = field(default_factory=lambda: ["validator"])
    status: str = "ACTIVE"
    joined_version: int = 1
    retired_version: int | None = None
    # Rotação de chave com sobreposição: durante a janela de graça as duas
    # chaves são aceitas; depois disso só a nova permanece válida.
    previous_public_key: bytes | None = None
    previous_key_id: str | None = None
    rotation_grace_until: str | None = None


@dataclass
class GovernancePolicy:
    policy_id: str
    version: int
    previous_digest: str
    members: Dict[str, MemberRecord]
    quorum_by_event: Dict[str, int]
    effective_at: str
    digest: str = ""
    signer_id: str = ""
    signature: str = ""

    def __post_init__(self) -> None:
        if not self.digest:
            from .byzantine import digest
            self.digest = digest(self.content())

    def content(self) -> dict:
        """Canonical content of the policy. Excludes the signature itself."""
        return {
            "policy_id": self.policy_id, "version": self.version,
            "previous_digest": self.previous_digest,
            "members": {k: _member_fingerprint(v) for k, v in sorted(self.members.items())},
            "quorum_by_event": dict(sorted(self.quorum_by_event.items())),
            "effective_at": self.effective_at,
            "digest": self.digest,
        }

    def active_members(self) -> Set[str]:
        return {m.member_id for m in self.members.values() if m.status == "ACTIVE"}

    def quorum_for(self, event_type: str) -> int:
        return self.quorum_by_event.get(event_type, self.quorum_by_event.get("DEFAULT", 1))


def policy_signing_bytes(policy: GovernancePolicy) -> bytes:
    """Bytes a policy version is signed over: content plus its digest."""
    return json.dumps(policy.content(), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sign_policy(policy: GovernancePolicy, *, identity: ReplicaIdentity) -> GovernancePolicy:
    """Return a copy of `policy` carrying an Ed25519 signature from `identity`."""
    signed = replace(policy, signer_id=identity.replica_id, signature="")
    signed.signature = base64.b64encode(
        identity.private_key.sign(policy_signing_bytes(signed))
    ).decode("ascii")
    return signed


def verify_policy_signature(policy: GovernancePolicy, public_keys: Dict[str, bytes]) -> bool:
    """True only when the version is signed and the key is one of `public_keys`."""
    if not policy.signer_id or not policy.signature:
        return False
    key = public_keys.get(policy.signer_id)
    if key is None:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(key).verify(
            base64.b64decode(policy.signature, validate=True),
            policy_signing_bytes(policy),
        )
        return True
    except Exception:
        return False


class MembershipLedger:
    """Versioned membership ledger.

    With `signer`, every version this ledger produces is signed. With
    `trusted_keys`, every version accepted by `apply()` must carry a valid
    signature from a known key — enforcement is opt-in so existing callers
    keep working unchanged.
    """

    def __init__(self, genesis: GovernancePolicy, *,
                 signer: ReplicaIdentity | None = None,
                 trusted_keys: Dict[str, bytes] | None = None) -> None:
        if genesis.version != 1:
            raise ValueError("genesis membership version must be 1")
        self.signer = signer
        self.trusted_keys_by_id = dict(trusted_keys) if trusted_keys else None
        if signer is not None and not genesis.signature:
            genesis = sign_policy(genesis, identity=signer)
        if self.trusted_keys_by_id is not None and not verify_policy_signature(
                genesis, self.trusted_keys_by_id):
            raise ValueError("genesis membership policy signature is missing or invalid")
        self.versions = [genesis]

    @property
    def current(self) -> GovernancePolicy:
        return self.versions[-1]

    def apply(self, policy: GovernancePolicy) -> None:
        if policy.version != self.current.version + 1 or policy.previous_digest != self.current.digest:
            raise ValueError("membership version does not extend current policy")
        if self.trusted_keys_by_id is not None and not verify_policy_signature(
                policy, self.trusted_keys_by_id):
            raise ValueError("membership policy signature is missing or invalid")
        self.versions.append(policy)

    def _emit(self, members: Dict[str, MemberRecord], now: datetime) -> GovernancePolicy:
        policy = GovernancePolicy(
            self.current.policy_id, self.current.version + 1, self.current.digest,
            members, dict(self.current.quorum_by_event), iso(now))
        return sign_policy(policy, identity=self.signer) if self.signer else policy

    def rotate_key(self, member_id: str, identity: ReplicaIdentity, now: datetime,
                   *, overlap_seconds: int = 0) -> GovernancePolicy:
        """Replace a member's key.

        With `overlap_seconds > 0` the previous key stays accepted until
        `now + overlap_seconds`, so in-flight messages signed with it are not
        dropped mid-rotation. Only one overlap window exists at a time: a new
        rotation supersedes any grace period still running.
        """
        old = self.current.members[member_id]
        if old.status != "ACTIVE":
            raise ValueError("cannot rotate a member that is not active")
        members = {k: MemberRecord(**asdict(v)) for k, v in self.current.members.items()}
        fresh = MemberRecord(
            member_id, old.region_id, identity.public_key_bytes, identity.key_id,
            list(old.roles), "ACTIVE", old.joined_version,
            previous_public_key=old.public_key if overlap_seconds > 0 else None,
            previous_key_id=old.key_id if overlap_seconds > 0 else None,
            rotation_grace_until=iso(now + timedelta(seconds=overlap_seconds))
            if overlap_seconds > 0 else None,
        )
        members[member_id] = fresh
        return self._emit(members, now)

    def revoke(self, member_id: str, now: datetime) -> GovernancePolicy:
        members = {k: MemberRecord(**asdict(v)) for k, v in self.current.members.items()}
        member = members[member_id]
        member.status = "REVOKED"
        member.retired_version = self.current.version + 1
        member.previous_public_key = None
        member.previous_key_id = None
        member.rotation_grace_until = None
        return self._emit(members, now)

    def trusted_keys(self) -> Dict[str, bytes]:
        return {m.member_id: m.public_key for m in self.current.members.values() if m.status == "ACTIVE"}

    def accepted_keys(self, now: datetime) -> Dict[str, List[bytes]]:
        """Keys a member may currently sign with.

        Includes the previous key while its rotation grace window is open.
        Revoked members expose no keys at all.
        """
        accepted: Dict[str, List[bytes]] = {}
        for member in self.current.members.values():
            if member.status != "ACTIVE":
                continue
            keys = [member.public_key]
            if (member.previous_public_key and member.rotation_grace_until
                    and now < parse(member.rotation_grace_until)):
                keys.append(member.previous_public_key)
            accepted[member.member_id] = keys
        return accepted

    def is_key_valid(self, member_id: str, public_key: bytes, now: datetime) -> bool:
        return public_key in self.accepted_keys(now).get(member_id, [])


@dataclass
class GovernedAction:
    action_id: str
    event_type: str
    payload: Dict[str, object]
    policy_version: int
    required_quorum: int
    created_at: str
    expires_at: str
    proposer_id: str
    state: str = "PENDING"
    confirmations: Set[str] = field(default_factory=set)
    rejection_reason: str | None = None
    applied: bool = False


class GovernanceEngine:
    FINAL = {"CONFIRMED", "REJECTED", "EXPIRED"}
    GUARDED = {"REGION_SPLIT", "REGION_MERGE", "SUBSTITUTION_CREATED", "MEMBERSHIP_CHANGE", "KEY_ROTATION", "KEY_REVOCATION"}

    def __init__(self, membership: MembershipLedger) -> None:
        self.membership = membership
        self.actions: Dict[str, GovernedAction] = {}

    def propose(self, event_type: str, payload: Dict[str, object], proposer_id: str,
                now: datetime, ttl_seconds: int = 60) -> GovernedAction:
        policy = self.membership.current
        if proposer_id not in policy.active_members():
            raise ValueError("proposer is not an active member")
        action = GovernedAction(f"action-{uuid4()}", event_type, payload, policy.version,
                                policy.quorum_for(event_type), iso(now),
                                iso(now + timedelta(seconds=ttl_seconds)), proposer_id)
        action.confirmations.add(proposer_id)
        self.actions[action.action_id] = action
        self._recompute(action, now)
        return action

    def confirm(self, action_id: str, member_id: str, now: datetime) -> GovernedAction:
        action = self.actions[action_id]
        self._expire(action, now)
        if action.state != "PENDING":
            return action
        policy = self.membership.versions[action.policy_version - 1]
        if member_id not in policy.active_members():
            raise ValueError("confirmer was not active in action policy version")
        action.confirmations.add(member_id)
        self._recompute(action, now)
        return action

    def reject(self, action_id: str, reason: str, now: datetime) -> GovernedAction:
        action = self.actions[action_id]
        if action.state == "PENDING":
            action.state = "REJECTED"; action.rejection_reason = reason
        return action

    def _expire(self, action: GovernedAction, now: datetime) -> None:
        if action.state == "PENDING" and now >= parse(action.expires_at):
            action.state = "EXPIRED"

    def _recompute(self, action: GovernedAction, now: datetime) -> None:
        self._expire(action, now)
        if action.state == "PENDING" and len(action.confirmations) >= action.required_quorum:
            action.state = "CONFIRMED"

    def can_apply(self, action_id: str) -> bool:
        action = self.actions[action_id]
        return action.state == "CONFIRMED" and not action.applied

    def apply_once(self, action_id: str, callback) -> object:
        action = self.actions[action_id]
        if action.event_type in self.GUARDED and not self.can_apply(action_id):
            raise ValueError("guarded action requires confirmation before application")
        if action.applied:
            raise ValueError("action already applied")
        result = callback(action.payload)
        action.applied = True
        return result


class PartitionedVotingNetwork:
    def __init__(self, engine: GovernanceEngine, partitions: List[Set[str]]) -> None:
        self.engine = engine
        self.partitions = partitions

    def visible_group(self, member_id: str) -> Set[str]:
        return next((group for group in self.partitions if member_id in group), {member_id})

    def vote_partition(self, action_id: str, origin: str, now: datetime) -> GovernedAction:
        action = self.engine.actions[action_id]
        for member in sorted(self.visible_group(origin)):
            self.engine.confirm(action_id, member, now)
        return action

    def heal(self) -> None:
        members = self.engine.membership.current.active_members()
        self.partitions = [set(members)]
