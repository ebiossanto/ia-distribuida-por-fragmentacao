from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from ncap_p0.protocol import make_message, validate_message
from .identity import ReplicaIdentity, verify_replica_envelope

REGISTRY_EVENT_TYPE = "REGISTRY_EVENT"
REGISTRY_CONFIRMATION_TYPE = "REGISTRY_CONFIRMATION"


def registry_event_envelope(*, source: str, organism_id: str, event: Any,
                            identity: ReplicaIdentity, now: datetime) -> dict:
    payload = {
        "organism_id": organism_id,
        "event": asdict(event) if hasattr(event, "__dataclass_fields__") else dict(event),
    }
    ncap_source = source if source.startswith("cell-") else f"cell-{source}"
    message = make_message(REGISTRY_EVENT_TYPE, ncap_source, "*", payload, ttl_seconds=300, now=now)
    return identity.sign_envelope(message)


def registry_confirmation_envelope(*, source: str, destination: str, organism_id: str,
                                   event_id: str, event_digest: str, logical_clock: int,
                                   identity: ReplicaIdentity, now: datetime,
                                   decision: str = "CONFIRM") -> dict:
    if decision not in ("CONFIRM", "REJECT"):
        raise ValueError(f"unsupported confirmation decision: {decision}")
    payload = {
        "organism_id": organism_id,
        "event_id": event_id,
        "event_digest": event_digest,
        "confirmer_id": identity.replica_id,
        "logical_clock": logical_clock,
        "decision": decision,
    }
    src = source if source.startswith("cell-") else f"cell-{source}"
    dst = destination if destination.startswith("cell-") else f"cell-{destination}"
    message = make_message(REGISTRY_CONFIRMATION_TYPE, src, dst, payload, ttl_seconds=300, now=now)
    return identity.sign_envelope(message)


def validate_signed_organizational_envelope(message: dict, trusted_identities: dict[str, bytes],
                                             now: datetime, expected_type: str) -> dict:
    validate_message(message, now=now, max_message_bytes=65536)
    if message["message_type"] != expected_type:
        raise ValueError(f"expected {expected_type}")
    if not verify_replica_envelope(message, trusted_identities):
        raise ValueError("replica identity verification failed")
    payload = message["payload"]
    if not payload.get("organism_id"):
        raise ValueError("missing organism identity")
    return payload


def validate_registry_event_envelope(message: dict, trusted_identities: dict[str, bytes], now: datetime) -> dict:
    payload = validate_signed_organizational_envelope(message, trusted_identities, now, REGISTRY_EVENT_TYPE)
    if not isinstance(payload.get("event"), dict):
        raise ValueError("invalid registry event payload")
    return payload


def validate_registry_confirmation_envelope(message: dict, trusted_identities: dict[str, bytes], now: datetime) -> dict:
    payload = validate_signed_organizational_envelope(message, trusted_identities, now, REGISTRY_CONFIRMATION_TYPE)
    required = {"event_id", "event_digest", "confirmer_id", "logical_clock", "decision"}
    if not required.issubset(payload) or payload["decision"] not in ("CONFIRM", "REJECT"):
        raise ValueError("invalid confirmation payload")
    if message["auth"]["replica_id"] != payload["confirmer_id"]:
        raise ValueError("confirmation signer mismatch")
    return payload


EQUIVOCATION_PROOF_TYPE = "EQUIVOCATION_PROOF"


def equivocation_proof_envelope(*, source: str, organism_id: str, proof,
                                identity: ReplicaIdentity, now: datetime) -> dict:
    payload = {
        "organism_id": organism_id,
        "proof": asdict(proof),
        "proof_digest": proof.proof_digest,
        "accused_id": proof.accused_id,
        "scope_id": proof.scope_id,
        "height": proof.height,
        "round": proof.round,
    }
    src = source if source.startswith("cell-") else f"cell-{source}"
    message = make_message(EQUIVOCATION_PROOF_TYPE, src, "*", payload, ttl_seconds=3600, now=now)
    return identity.sign_envelope(message)


def validate_equivocation_proof_envelope(message: dict, trusted_identities: dict[str, bytes],
                                         now: datetime) -> dict:
    payload = validate_signed_organizational_envelope(
        message, trusted_identities, now, EQUIVOCATION_PROOF_TYPE
    )
    required = {"proof", "proof_digest", "accused_id", "scope_id", "height", "round"}
    if not required.issubset(payload) or not isinstance(payload["proof"], dict):
        raise ValueError("invalid equivocation proof payload")
    if payload["proof"].get("proof_digest") != payload["proof_digest"]:
        raise ValueError("proof digest mismatch in envelope")
    return payload
