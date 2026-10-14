from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, Iterable
from uuid import uuid4

MESSAGE_TYPES = {"HELLO", "DESCRIBE", "HEARTBEAT", "TASK", "RESULT", "ACK", "ERROR", "GOODBYE", "REGISTRY_EVENT", "REGISTRY_CONFIRMATION", "EQUIVOCATION_PROOF", "JOINT_CONFIG_VOTE", "JOINT_SYNC_SUMMARY", "JOINT_SYNC_REQUEST", "JOINT_SYNC_RESPONSE"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def isoformat(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def make_message(message_type: str, source: str, destination: str,
                 payload: Dict[str, Any], *, correlation_id: str | None = None,
                 max_hops: int = 8, ttl_seconds: int = 10, now: datetime | None = None) -> Dict[str, Any]:
    if message_type not in MESSAGE_TYPES:
        raise ValueError(f"unsupported message type: {message_type}")
    now = now or utc_now()
    from datetime import timedelta
    return {
        "version": "0.1",
        "message_id": f"msg-{uuid4()}",
        "message_type": message_type,
        "source": source,
        "destination": destination,
        "created_at": isoformat(now),
        "expires_at": isoformat(now + timedelta(seconds=ttl_seconds)),
        "hop_count": 0,
        "max_hops": max_hops,
        "correlation_id": correlation_id or f"corr-{uuid4()}",
        "content_type": "application/vnd.ncap+json",
        "payload": deepcopy(payload),
    }


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate_message(message: Dict[str, Any], *, now: datetime | None = None,
                     max_message_bytes: int = 4096) -> None:
    allowed = {"auth"}
    required = {
        "version", "message_id", "message_type", "source", "destination",
        "created_at", "expires_at", "hop_count", "max_hops",
        "correlation_id", "content_type", "payload",
    }
    missing = required.difference(message)
    if missing:
        raise ValueError(f"missing fields: {sorted(missing)}")
    if set(message).difference(required | allowed):
        raise ValueError("unknown envelope fields are not permitted")
    if message["version"] != "0.1":
        raise ValueError("unsupported protocol version")
    if message["message_type"] not in MESSAGE_TYPES:
        raise ValueError("unsupported message type")
    if not isinstance(message["payload"], dict):
        raise ValueError("payload must be an object")
    if not isinstance(message["hop_count"], int) or not isinstance(message["max_hops"], int):
        raise ValueError("hop counters must be integers")
    if message["hop_count"] < 0 or message["max_hops"] < 1:
        raise ValueError("invalid hop counters")
    if message["hop_count"] >= message["max_hops"]:
        raise ValueError("maximum hop count reached")
    encoded = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(encoded) > max_message_bytes:
        raise ValueError("message exceeds size limit")
    current = now or utc_now()
    if parse_time(message["expires_at"]) <= current:
        raise ValueError("message expired")
    if parse_time(message["created_at"]) > current:
        raise ValueError("message creation time is in the future")


def validate_with_jsonschema(message: Dict[str, Any], schema_path: str | Path) -> None:
    """Optional full validation. Requires the third-party 'jsonschema' package."""
    try:
        import jsonschema
    except ImportError as exc:
        raise RuntimeError("install the optional dependency: pip install jsonschema") from exc
    schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(message)
