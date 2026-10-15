from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable

import base64
import hashlib
import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

DEFAULT_BATCH_SIZE = 16
MAX_BATCH_SIZE = 64

from ncap_p0.protocol import make_message, validate_message
from .anti_entropy import JointAntiEntropy
from .identity import ReplicaIdentity, verify_replica_envelope

SUMMARY_TYPE = "JOINT_SYNC_SUMMARY"
REQUEST_TYPE = "JOINT_SYNC_REQUEST"
RESPONSE_TYPE = "JOINT_SYNC_RESPONSE"


def _address(value: str) -> str:
    return value if value == "*" or value.startswith("cell-") else f"cell-{value}"


def _signed_message(message_type: str, source: str, destination: str, payload: dict,
                    identity: ReplicaIdentity, now: datetime, correlation_id: str | None = None) -> dict:
    message = make_message(message_type, _address(source), _address(destination), payload,
                           ttl_seconds=300, max_hops=8, correlation_id=correlation_id, now=now)
    return identity.sign_envelope(message)


def create_summary_envelope(manager, identity: ReplicaIdentity, destination: str,
                            now: datetime) -> dict:
    summaries = JointAntiEntropy.summaries(manager)
    payload = {
        "organism_id": manager.organism_id,
        "sender_id": identity.replica_id,
        "summaries": [{
            "action_id": item.action_id,
            "old_version": item.old_version,
            "new_version": item.new_version,
            "new_policy_digest": item.new_policy_digest,
            "state": item.state,
            "message_ids": sorted(item.message_ids),
        } for item in summaries.values()],
    }
    return _signed_message(SUMMARY_TYPE, identity.replica_id, destination, payload, identity, now)


def validate_sync_envelope(message: dict, trusted: Dict[str, bytes], now: datetime,
                           expected_type: str) -> dict:
    validate_message(message, now=now, max_message_bytes=262144)
    if message["message_type"] != expected_type:
        raise ValueError(f"expected {expected_type}")
    if not verify_replica_envelope(message, trusted):
        raise ValueError("anti-entropy identity verification failed")
    payload = message["payload"]
    if payload.get("sender_id") != message["auth"]["replica_id"]:
        raise ValueError("anti-entropy signer mismatch")
    if not payload.get("organism_id"):
        raise ValueError("missing organism id")
    return payload


def create_request_from_summary(manager, summary_envelope: dict, identity: ReplicaIdentity,
                                now: datetime) -> dict:
    remote = summary_envelope["payload"]
    if remote["organism_id"] != manager.organism_id:
        raise ValueError("summary belongs to another organism")
    local = JointAntiEntropy.summaries(manager)
    requests = []
    conflicts = []
    for item in remote.get("summaries", []):
        action_id = item["action_id"]
        if action_id not in local:
            continue
        own = local[action_id]
        remote_identity = (item["old_version"], item["new_version"], item["new_policy_digest"])
        own_identity = (own.old_version, own.new_version, own.new_policy_digest)
        if remote_identity != own_identity:
            conflicts.append({"action_id": action_id, "reason": "candidate policy divergence"})
            continue
        missing = sorted(set(item["message_ids"]) - set(own.message_ids))
        if missing:
            requests.append({"action_id": action_id, "message_ids": missing,
                             "new_policy_digest": own.new_policy_digest})
    payload = {
        "organism_id": manager.organism_id,
        "sender_id": identity.replica_id,
        "requests": requests,
        "conflicts": conflicts,
        "summary_message_id": summary_envelope["message_id"],
    }
    return _signed_message(REQUEST_TYPE, identity.replica_id, remote["sender_id"], payload,
                           identity, now, correlation_id=summary_envelope["correlation_id"])


def _cursor_body(*, request_message_id: str, correlation_id: str,
                 snapshot: list[dict], offset: int, batch_size: int,
                 expires_at: str, signer_id: str,
                 requester_replica_id: str) -> dict:
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "version": 1,
        "request_message_id": request_message_id,
        "correlation_id": correlation_id,
        "snapshot": snapshot,
        "snapshot_digest": hashlib.sha256(canonical).hexdigest(),
        "offset": offset,
        "batch_size": batch_size,
        "expires_at": expires_at,
        "signer_id": signer_id,
        "requester_replica_id": requester_replica_id,
    }


def _encode_cursor(body: dict, identity: ReplicaIdentity) -> str:
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    signature = identity.private_key.sign(encoded)
    token = {
        "body": base64.urlsafe_b64encode(encoded).decode("ascii"),
        "signature": base64.urlsafe_b64encode(signature).decode("ascii"),
    }
    return base64.urlsafe_b64encode(
        json.dumps(token, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")


def _decode_cursor(token: str, identity: ReplicaIdentity,
                   request_envelope: dict, now: datetime) -> dict:
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        wrapper = json.loads(raw.decode("utf-8"))
        encoded = base64.urlsafe_b64decode(wrapper["body"].encode("ascii"))
        signature = base64.urlsafe_b64decode(wrapper["signature"].encode("ascii"))
        body = json.loads(encoded.decode("utf-8"))
        Ed25519PublicKey.from_public_bytes(identity.public_key_bytes).verify(signature, encoded)
    except Exception as exc:
        raise ValueError("invalid opaque pagination cursor") from exc
    if body.get("signer_id") != identity.replica_id:
        raise ValueError("cursor signer mismatch")
    if body.get("request_message_id") != request_envelope["message_id"]:
        raise ValueError("cursor belongs to another request")
    if body.get("correlation_id") != request_envelope["correlation_id"]:
        raise ValueError("cursor correlation mismatch")
    if body.get("requester_replica_id") != request_envelope["payload"]["sender_id"]:
        raise ValueError("cursor requester mismatch")
    expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    if now >= expires:
        raise ValueError("opaque pagination cursor expired")
    snapshot = body.get("snapshot")
    if not isinstance(snapshot, list):
        raise ValueError("invalid cursor snapshot")
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if hashlib.sha256(canonical).hexdigest() != body.get("snapshot_digest"):
        raise ValueError("cursor snapshot digest mismatch")
    return body


def _requested_snapshot(manager, request: dict) -> list[dict]:
    available = []
    for item in request.get("requests", []):
        action_id = item["action_id"]
        joint = manager.pending.get(action_id)
        if joint is None:
            continue
        if joint.new_policy.digest != item["new_policy_digest"]:
            raise ValueError("request candidate digest mismatch")
        envelopes = manager.store.joint_vote_envelopes_by_message_ids(
            action_id, set(item["message_ids"])
        )
        for envelope in envelopes:
            available.append({"action_id": action_id, "message_id": envelope["message_id"]})
    available.sort(key=lambda item: (item["action_id"], item["message_id"]))
    return available


def create_response_from_request(manager, request_envelope: dict, identity: ReplicaIdentity,
                                 now: datetime, *, cursor: str | None = None,
                                 batch_size: int = DEFAULT_BATCH_SIZE,
                                 requester_replica_id: str | None = None) -> dict:
    request = request_envelope["payload"]
    if requester_replica_id is None:
        requester_replica_id = request["sender_id"]
    if request["organism_id"] != manager.organism_id:
        raise ValueError("request belongs to another organism")
    if not isinstance(batch_size, int) or batch_size < 1 or batch_size > MAX_BATCH_SIZE:
        raise ValueError("invalid anti-entropy batch size")
    if cursor is None:
        snapshot = _requested_snapshot(manager, request)
        offset = 0
        effective_batch_size = batch_size
        expires_at = (now.astimezone(timezone.utc) + timedelta(minutes=5)).isoformat().replace("+00:00", "Z")
    else:
        if not isinstance(cursor, str):
            raise ValueError("cursor must be an opaque string")
        body = _decode_cursor(cursor, identity, request_envelope, now)
        snapshot = body["snapshot"]
        offset = body["offset"]
        effective_batch_size = body["batch_size"]
        expires_at = body["expires_at"]
        if batch_size != DEFAULT_BATCH_SIZE and batch_size != effective_batch_size:
            raise ValueError("batch size cannot change during snapshot pagination")
    selected = snapshot[offset:offset + effective_batch_size]
    grouped = {}
    for item in selected:
        envelopes = manager.store.joint_vote_envelopes_by_message_ids(
            item["action_id"], {item["message_id"]}
        )
        if len(envelopes) != 1:
            raise ValueError("snapshot envelope is no longer available")
        grouped.setdefault(item["action_id"], []).append(envelopes[0])
    next_offset = offset + len(selected)
    has_more = next_offset < len(snapshot)
    next_cursor = None
    if has_more:
        body = _cursor_body(
            request_message_id=request_envelope["message_id"],
            correlation_id=request_envelope["correlation_id"],
            snapshot=snapshot,
            offset=next_offset,
            batch_size=effective_batch_size,
            expires_at=expires_at,
            signer_id=identity.replica_id,
            requester_replica_id=requester_replica_id,
        )
        next_cursor = _encode_cursor(body, identity)
    payload = {
        "organism_id": manager.organism_id,
        "sender_id": identity.replica_id,
        "request_message_id": request_envelope["message_id"],
        "responses": [{"action_id": action_id, "envelopes": envelopes}
                      for action_id, envelopes in sorted(grouped.items())],
        "page": {
            "item_count": len(selected),
            "total_items": len(snapshot),
            "has_more": has_more,
            "next_cursor": next_cursor,
            "snapshot_digest": hashlib.sha256(
                json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        },
    }
    return _signed_message(RESPONSE_TYPE, identity.replica_id, request["sender_id"], payload,
                           identity, now, correlation_id=request_envelope["correlation_id"])


def ingest_response(manager, response_envelope: dict, now: datetime) -> dict:
    payload = response_envelope["payload"]
    if payload["organism_id"] != manager.organism_id:
        raise ValueError("response belongs to another organism")
    imported = 0
    received_ids = []
    for batch in payload.get("responses", []):
        action_id = batch["action_id"]
        if action_id not in manager.pending:
            continue
        for envelope in batch.get("envelopes", []):
            if envelope["message_id"] in manager.store.joint_vote_message_ids(action_id):
                continue
            manager.ingest_vote_envelope(envelope, now)
            imported += 1
            received_ids.append(envelope["message_id"])
    return {"imported": imported, "message_ids": sorted(received_ids)}


class NCAPAntiEntropySession:
    """Four-step authenticated summary/request/response/import exchange."""

    @staticmethod
    def synchronize(requester, responder, requester_identity: ReplicaIdentity,
                    responder_identity: ReplicaIdentity, now: datetime) -> dict:
        summary = create_summary_envelope(responder, responder_identity,
                                          requester_identity.replica_id, now)
        validate_sync_envelope(summary, requester.trusted_identities, now, SUMMARY_TYPE)
        request = create_request_from_summary(requester, summary, requester_identity, now)
        request_payload = validate_sync_envelope(request, responder.trusted_identities, now, REQUEST_TYPE)
        if request_payload.get("conflicts"):
            return {"summary": summary, "request": request, "response": None,
                    "imported": 0, "conflicts": request_payload["conflicts"]}
        responses = []
        imported = 0
        message_ids = []
        cursor = None
        snapshot_digest = None
        while True:
            response = create_response_from_request(
                responder, request, responder_identity, now,
                cursor=cursor, batch_size=DEFAULT_BATCH_SIZE,
                requester_replica_id=requester_identity.replica_id,
            )
            payload = validate_sync_envelope(
                response, requester.trusted_identities, now, RESPONSE_TYPE
            )
            if payload.get("request_message_id") != request["message_id"]:
                raise ValueError("response references another request")
            page = payload.get("page")
            if not isinstance(page, dict):
                raise ValueError("invalid response pagination metadata")
            if snapshot_digest is None:
                snapshot_digest = page.get("snapshot_digest")
            elif page.get("snapshot_digest") != snapshot_digest:
                raise ValueError("pagination snapshot changed between pages")
            result = ingest_response(requester, response, now)
            imported += result["imported"]
            message_ids.extend(result["message_ids"])
            responses.append(response)
            if not page.get("has_more"):
                break
            next_cursor = page.get("next_cursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                raise ValueError("missing opaque continuation cursor")
            cursor = next_cursor
        return {"summary": summary, "request": request,
                "response": responses[0] if responses else None,
                "responses": responses, "page_count": len(responses),
                "imported": imported, "message_ids": sorted(message_ids),
                "conflicts": []}