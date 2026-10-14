"""Membros, política versionada e estados formais de confirmação (NCAP P0.8).

Uma política de membros responde a três perguntas que o P0.7 deixou em aberto:

1. **Quem pode falar?** (membros ativos e suas chaves)
2. **Quem pode votar?** (elegibilidade por evento)
3. **Quanto vale cada voto?** (quorum por tipo de evento e prazo de decisão)

A política é versionada, encadeada pela digest da versão anterior e assinada por
um membro ativo. Alterar membros ou quoruns sem assinatura é rejeitado.

Modo não declarado (compatibilidade P0.7)
-----------------------------------------
Política sem membros declarados mantém o comportamento anterior: qualquer
identidade explicitamente confiável é elegível e o quorum vem de
``confirmation_quorum``. Ao adotar a primeira política, o sistema passa ao modo
declarado e passa a valer a lista de membros.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from typing import Dict, List, Optional, Tuple

from .identity import ReplicaIdentity, verify_replica_envelope

# --- estados formais de confirmação -----------------------------------------

CONFIRMATION_PENDING = "PENDING"
CONFIRMATION_CONFIRMED = "CONFIRMED"
CONFIRMATION_REJECTED = "REJECTED"
CONFIRMATION_EXPIRED = "EXPIRED"
CONFIRMATION_STATES = (
    CONFIRMATION_PENDING,
    CONFIRMATION_CONFIRMED,
    CONFIRMATION_REJECTED,
    CONFIRMATION_EXPIRED,
)

# --- estados de membro -------------------------------------------------------

MEMBER_ACTIVE = "ACTIVE"
MEMBER_REVOKED = "REVOKED"
MEMBER_STATUSES = (MEMBER_ACTIVE, MEMBER_REVOKED)

# --- classes de evento -------------------------------------------------------

#: Eventos que exigem confirmação distribuída para valer.
CRITICAL_EVENT_TYPES = frozenset({
    "REGION_DEGRADED",
    "REGION_RECOVERED",
    "SUBSTITUTION_CREATED",
    "SUBSTITUTION_REVOKED",
    "REGION_SPLIT",
    "REGION_MERGE",
})

#: Eventos cujo **efeito** fica retido até o quorum (tranca estrutural).
STRUCTURAL_EVENT_TYPES = frozenset({
    "REGION_SPLIT",
    "REGION_MERGE",
    "SUBSTITUTION_CREATED",
})

DECISION_CONFIRM = "CONFIRM"
DECISION_REJECT = "REJECT"
DECISIONS = (DECISION_CONFIRM, DECISION_REJECT)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _digest(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass
class MemberEntry:
    """Um membro declarado e sua chave pública Ed25519 (base64, 32 bytes)."""

    replica_id: str
    public_key: str
    status: str = MEMBER_ACTIVE
    key_id: str = ""

    def __post_init__(self) -> None:
        if not self.replica_id:
            raise ValueError("member requires replica_id")
        if self.status not in MEMBER_STATUSES:
            raise ValueError(f"unsupported member status: {self.status}")
        try:
            raw = base64.b64decode(self.public_key, validate=True)
        except Exception as exc:  # pragma: no cover - mensagem clara
            raise ValueError("member public key must be base64") from exc
        if len(raw) != 32:
            raise ValueError("ed25519 public key must be 32 bytes")
        if not self.key_id:
            self.key_id = f"ed25519:{self.replica_id}:{hashlib.sha256(raw).hexdigest()[:24]}"

    @classmethod
    def from_identity(cls, identity: ReplicaIdentity, status: str = MEMBER_ACTIVE) -> "MemberEntry":
        encoded = base64.b64encode(identity.public_key_bytes).decode("ascii")
        return cls(identity.replica_id, encoded, status)

    @property
    def key_bytes(self) -> bytes:
        return base64.b64decode(self.public_key)

    def to_dict(self) -> dict:
        return {"replica_id": self.replica_id, "public_key": self.public_key,
                "status": self.status, "key_id": self.key_id}

    @classmethod
    def from_dict(cls, data: dict) -> "MemberEntry":
        return cls(data["replica_id"], data["public_key"], data.get("status", MEMBER_ACTIVE),
                   data.get("key_id", ""))


@dataclass
class MembershipPolicy:
    """Política de membros versionada, encadeada e assinável."""

    organism_id: str = ""
    version: int = 1
    members: Dict[str, MemberEntry] = field(default_factory=dict)
    quorum_by_event: Dict[str, int] = field(default_factory=dict)
    default_quorum: int = 2
    confirmation_ttl_seconds: int = 300
    previous_digest: str = ""
    created_at: str = ""

    # -- predicados ---------------------------------------------------------

    @property
    def declared(self) -> bool:
        return bool(self.members)

    def active_member_ids(self) -> List[str]:
        return sorted(m.replica_id for m in self.members.values() if m.status == MEMBER_ACTIVE)

    def is_eligible(self, replica_id: str) -> bool:
        """Pode esta identidade votar/agir sob esta política?"""
        if not self.declared:
            return True
        entry = self.members.get(replica_id)
        return entry is not None and entry.status == MEMBER_ACTIVE

    def public_key_of(self, replica_id: str) -> Optional[bytes]:
        entry = self.members.get(replica_id)
        return entry.key_bytes if entry else None

    def quorum_for(self, event_type: str) -> int:
        quorum = int(self.quorum_by_event.get(event_type, self.default_quorum))
        if self.declared:
            quorum = min(quorum, len(self.active_member_ids()))
        return max(1, quorum)

    def requires_structural_lock(self) -> bool:
        """A tranca estrutural só faz sentido se o quorum for maior que um."""
        return any(self.quorum_for(kind) > 1 for kind in STRUCTURAL_EVENT_TYPES)

    # -- validação ----------------------------------------------------------

    def validate(self) -> "MembershipPolicy":
        if not self.organism_id:
            raise ValueError("membership policy requires organism_id")
        if self.version < 1:
            raise ValueError("membership policy version must be positive")
        if self.default_quorum < 1:
            raise ValueError("default quorum must be positive")
        if self.confirmation_ttl_seconds < 1:
            raise ValueError("confirmation ttl must be positive")
        for event_type, quorum in self.quorum_by_event.items():
            if not isinstance(quorum, int) or quorum < 1:
                raise ValueError(f"quorum for {event_type} must be a positive integer")
            if event_type not in CRITICAL_EVENT_TYPES:
                raise ValueError(f"quorum declared for non-critical event: {event_type}")
        for replica_id, entry in self.members.items():
            if entry.replica_id != replica_id:
                raise ValueError("member key must match member replica_id")
        if self.declared and not self.active_member_ids():
            raise ValueError("membership policy has no active member")
        return self

    # -- serialização -------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "organism_id": self.organism_id,
            "version": self.version,
            "members": {k: v.to_dict() for k, v in sorted(self.members.items())},
            "quorum_by_event": dict(sorted(self.quorum_by_event.items())),
            "default_quorum": self.default_quorum,
            "confirmation_ttl_seconds": self.confirmation_ttl_seconds,
            "previous_digest": self.previous_digest,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MembershipPolicy":
        members = {k: MemberEntry.from_dict(v) for k, v in (data.get("members") or {}).items()}
        return cls(
            organism_id=data.get("organism_id", ""),
            version=int(data.get("version", 1)),
            members=members,
            quorum_by_event={k: int(v) for k, v in (data.get("quorum_by_event") or {}).items()},
            default_quorum=int(data.get("default_quorum", 2)),
            confirmation_ttl_seconds=int(data.get("confirmation_ttl_seconds", 300)),
            previous_digest=data.get("previous_digest", ""),
            created_at=data.get("created_at", ""),
        )

    def digest(self) -> str:
        return _digest(self.to_dict())

    @classmethod
    def declare(cls, organism_id: str, identities: List[ReplicaIdentity], *,
                version: int = 1, default_quorum: int = 2,
                quorum_by_event: Dict[str, int] | None = None,
                confirmation_ttl_seconds: int = 300,
                previous_digest: str = "", created_at: str = "") -> "MembershipPolicy":
        policy = cls(
            organism_id=organism_id,
            version=version,
            members={i.replica_id: MemberEntry.from_identity(i) for i in identities},
            quorum_by_event=dict(quorum_by_event or {}),
            default_quorum=default_quorum,
            confirmation_ttl_seconds=confirmation_ttl_seconds,
            previous_digest=previous_digest,
            created_at=created_at,
        )
        return policy.validate()

    def with_revoked(self, replica_id: str) -> "MembershipPolicy":
        """Retorna uma cópia desta política com ``replica_id`` revogado."""
        if replica_id not in self.members:
            raise ValueError(f"unknown member: {replica_id}")
        clone = MembershipPolicy.from_dict(self.to_dict())
        clone.members[replica_id].status = MEMBER_REVOKED
        return clone.validate()


# -- assinatura e validação do envelope de política ---------------------------

def sign_membership_policy(policy: MembershipPolicy, *, identity: ReplicaIdentity,
                           now: datetime) -> dict:
    """Assina a política com a identidade do membro proponente."""
    policy.validate()
    body = {
        "organism_id": policy.organism_id,
        "policy": policy.to_dict(),
        "digest": policy.digest(),
        "signed_at": _iso(now),
    }
    return identity.sign_envelope(body)


def decode_membership_policy_envelope(envelope: dict, trusted_identities: dict[str, bytes], *,
                                      organism_id: str,
                                      previous_digest: Optional[str] = None) -> Tuple[str, MembershipPolicy]:
    """Valida assinatura, organismo, digest interna e encadeamento da política.

    Retorna o identificador do signatário e a política decodificada.
    A elegibilidade do signatário é verificada pelo chamador, pois depende da
    política vigente.
    """
    if not isinstance(envelope, dict) or "policy" not in envelope:
        raise ValueError("invalid membership policy envelope")
    if not verify_replica_envelope(envelope, trusted_identities):
        raise ValueError("membership policy signature rejected")
    if envelope.get("organism_id") != organism_id:
        raise ValueError("membership policy belongs to another organism")
    policy = MembershipPolicy.from_dict(envelope["policy"])
    policy.validate()
    if envelope.get("digest") != policy.digest():
        raise ValueError("membership policy digest mismatch")
    if previous_digest is not None and policy.previous_digest != previous_digest:
        raise ValueError("membership policy chain mismatch")
    signer = envelope["auth"]["replica_id"]
    return signer, policy
