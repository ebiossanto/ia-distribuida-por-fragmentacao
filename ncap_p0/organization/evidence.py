from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict

from .byzantine import (
    EquivocationProof, Proposal, SignedProposal, verify_equivocation_proof,
)
from .event_envelope import (
    equivocation_proof_envelope, validate_equivocation_proof_envelope,
)
from .identity import ReplicaIdentity
from .persistence import SQLiteOrganismStore


def isoformat(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def proposal_from_dict(raw: dict) -> Proposal:
    return Proposal(**raw)


def signed_proposal_from_dict(raw: dict) -> SignedProposal:
    return SignedProposal(proposal_from_dict(raw["proposal"]), raw["signer_id"], raw["signature"])


def proof_from_dict(raw: dict) -> EquivocationProof:
    return EquivocationProof(
        scope_id=raw["scope_id"], height=raw["height"], round=raw["round"],
        accused_id=raw["accused_id"], first=signed_proposal_from_dict(raw["first"]),
        second=signed_proposal_from_dict(raw["second"]), detected_by=raw["detected_by"],
        proof_digest=raw["proof_digest"],
    )


class PersistentEvidenceRegistry:
    """Local durable evidence ledger with authenticated NCAP ingestion."""

    def __init__(self, organism_id: str, replica_id: str, store: SQLiteOrganismStore,
                 identity: ReplicaIdentity, trusted_identities: Dict[str, bytes],
                 validator_keys: Dict[str, bytes], confirmation_quorum: int = 2) -> None:
        self.organism_id = organism_id
        self.replica_id = replica_id
        self.store = store
        self.identity = identity
        self.trusted_identities = dict(trusted_identities)
        self.validator_keys = dict(validator_keys)
        self.confirmation_quorum = confirmation_quorum

    def publish(self, proof: EquivocationProof, now: datetime) -> dict:
        if not verify_equivocation_proof(proof, self.validator_keys):
            raise ValueError("cannot publish invalid equivocation proof")
        envelope = equivocation_proof_envelope(
            source=self.replica_id, organism_id=self.organism_id,
            proof=proof, identity=self.identity, now=now,
        )
        from dataclasses import asdict
        self.store.save_evidence(
            organism_id=self.organism_id, proof=asdict(proof), reporter_id=self.replica_id,
            status="VERIFIED", seen_at=isoformat(now), envelope=envelope,
        )
        return envelope

    def ingest(self, envelope: dict, now: datetime) -> tuple[EquivocationProof, bool]:
        payload = validate_equivocation_proof_envelope(envelope, self.trusted_identities, now)
        if payload["organism_id"] != self.organism_id:
            raise ValueError("evidence belongs to another organism")
        proof = proof_from_dict(payload["proof"])
        valid = verify_equivocation_proof(proof, self.validator_keys)
        status = "VERIFIED" if valid else "REJECTED"
        error = None if valid else "cryptographic proof verification failed"
        inserted = self.store.save_evidence(
            organism_id=self.organism_id, proof=payload["proof"],
            reporter_id=envelope["auth"]["replica_id"], status=status,
            seen_at=isoformat(now), envelope=envelope, verification_error=error,
        )
        if not valid:
            raise ValueError(error)
        return proof, inserted

    def confirm(self, proof_digest: str, confirmer_id: str, now: datetime) -> dict:
        record = self.store.get_evidence(proof_digest)
        if record is None or record["status"] not in {"VERIFIED", "CONFIRMED"}:
            raise ValueError("only verified evidence can be confirmed")
        self.store.confirm_evidence(proof_digest, confirmer_id, isoformat(now))
        record = self.store.get_evidence(proof_digest)
        if len(record["confirmers"]) >= self.confirmation_quorum:
            self.store.update_evidence_status(proof_digest, "CONFIRMED", isoformat(now))
            record = self.store.get_evidence(proof_digest)
        return record
