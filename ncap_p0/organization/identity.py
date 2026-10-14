from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from copy import deepcopy

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption


def canonical_bytes(message: dict) -> bytes:
    unsigned = deepcopy(message)
    unsigned.pop("auth", None)
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


@dataclass
class ReplicaIdentity:
    replica_id: str
    private_key: Ed25519PrivateKey

    @classmethod
    def generate(cls, replica_id: str) -> "ReplicaIdentity":
        return cls(replica_id, Ed25519PrivateKey.generate())

    @classmethod
    def from_private_bytes(cls, replica_id: str, raw: bytes) -> "ReplicaIdentity":
        return cls(replica_id, Ed25519PrivateKey.from_private_bytes(raw))

    @property
    def public_key_bytes(self) -> bytes:
        return self.private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    @property
    def private_key_bytes(self) -> bytes:
        return self.private_key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())

    @property
    def key_id(self) -> str:
        fingerprint = hashlib.sha256(self.public_key_bytes).hexdigest()[:24]
        return f"ed25519:{self.replica_id}:{fingerprint}"

    def sign_envelope(self, message: dict) -> dict:
        signed = deepcopy(message)
        signature = self.private_key.sign(canonical_bytes(signed))
        signed["auth"] = {
            "algorithm": "Ed25519",
            "key_id": self.key_id,
            "replica_id": self.replica_id,
            "signature": base64.b64encode(signature).decode("ascii"),
        }
        return signed


def verify_replica_envelope(message: dict, trusted_identities: dict[str, bytes]) -> bool:
    auth = message.get("auth")
    if not isinstance(auth, dict) or auth.get("algorithm") != "Ed25519":
        return False
    replica_id = auth.get("replica_id")
    public_bytes = trusted_identities.get(replica_id)
    if public_bytes is None:
        return False
    expected_fingerprint = hashlib.sha256(public_bytes).hexdigest()[:24]
    if auth.get("key_id") != f"ed25519:{replica_id}:{expected_fingerprint}":
        return False
    try:
        signature = base64.b64decode(auth["signature"], validate=True)
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(signature, canonical_bytes(message))
        return True
    except Exception:
        return False
