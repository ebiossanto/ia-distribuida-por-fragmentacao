from __future__ import annotations

import hashlib
import hmac
import json
from copy import deepcopy
from typing import Any, Dict

AUTH_ALGORITHM = "HMAC-SHA256"


def canonical_bytes(message: Dict[str, Any]) -> bytes:
    unsigned = deepcopy(message)
    unsigned.pop("auth", None)
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_message(message: Dict[str, Any], key_id: str, secret: bytes) -> Dict[str, Any]:
    signed = deepcopy(message)
    digest = hmac.new(secret, canonical_bytes(signed), hashlib.sha256).hexdigest()
    signed["auth"] = {"algorithm": AUTH_ALGORITHM, "key_id": key_id, "signature": digest}
    return signed


def verify_message(message: Dict[str, Any], trusted_keys: Dict[str, bytes]) -> bool:
    auth = message.get("auth")
    if not isinstance(auth, dict) or auth.get("algorithm") != AUTH_ALGORITHM:
        return False
    key_id = auth.get("key_id")
    signature = auth.get("signature")
    secret = trusted_keys.get(key_id)
    if secret is None or not isinstance(signature, str):
        return False
    expected = hmac.new(secret, canonical_bytes(message), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
