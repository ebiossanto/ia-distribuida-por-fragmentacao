from __future__ import annotations

from datetime import datetime
from ncap_p0.protocol import make_message, validate_message
from .identity import ReplicaIdentity, verify_replica_envelope

JOINT_CONFIG_VOTE_TYPE = "JOINT_CONFIG_VOTE"


def joint_vote_envelope(*, source: str, destination: str, organism_id: str,
                        action_id: str, electorate: str, old_version: int,
                        new_version: int, new_policy_digest: str,
                        identity: ReplicaIdentity, now: datetime) -> dict:
    if electorate not in {"OLD", "NEW"}:
        raise ValueError("electorate must be OLD or NEW")
    payload = {
        "organism_id": organism_id,
        "action_id": action_id,
        "electorate": electorate,
        "member_id": identity.replica_id,
        "old_version": old_version,
        "new_version": new_version,
        "new_policy_digest": new_policy_digest,
        "decision": "CONFIRM",
    }
    src = source if source.startswith("cell-") else f"cell-{source}"
    dst = destination if destination == "*" or destination.startswith("cell-") else f"cell-{destination}"
    return identity.sign_envelope(
        make_message(JOINT_CONFIG_VOTE_TYPE, src, dst, payload, ttl_seconds=1800, now=now)
    )


def validate_joint_vote_envelope(message: dict, trusted_keys: dict[str, bytes],
                                 now: datetime) -> dict:
    validate_message(message, now=now, max_message_bytes=65536)
    if message["message_type"] != JOINT_CONFIG_VOTE_TYPE:
        raise ValueError("not a joint configuration vote")
    if not verify_replica_envelope(message, trusted_keys):
        raise ValueError("joint vote identity verification failed")
    payload = message["payload"]
    required = {"organism_id", "action_id", "electorate", "member_id", "old_version",
                "new_version", "new_policy_digest", "decision"}
    if not required.issubset(payload) or payload["electorate"] not in {"OLD", "NEW"}:
        raise ValueError("invalid joint vote payload")
    if payload["decision"] != "CONFIRM":
        raise ValueError("unsupported joint vote decision")
    if message["auth"]["replica_id"] != payload["member_id"]:
        raise ValueError("joint vote signer mismatch")
    return payload
