from .models import CellProfile, CompetenceVector, ResourceProfile, Group, Region
from .grouping import GroupFormationConfig, form_groups, affinity
from .regions import (
    RegionFormationConfig,
    RegionEvolutionConfig,
    RegionEvent,
    build_region,
    form_regions,
    group_affinity,
    region_affinity,
    split_region,
    merge_regions,
)

__all__ = [
    "CellProfile", "CompetenceVector", "ResourceProfile", "Group", "Region",
    "GroupFormationConfig", "form_groups", "affinity",
    "RegionFormationConfig", "RegionEvolutionConfig", "RegionEvent",
    "build_region", "form_regions", "group_affinity", "region_affinity",
    "split_region", "merge_regions",
    "RegistryPolicy", "RegionObservation", "RegionRecord", "SubstitutionLease",
    "RegistryEvent", "OrganismRegistryReplica", "gossip_round",
    "SQLiteOrganismStore", "registry_event_envelope", "validate_registry_event_envelope",
    "ReplicaIdentity", "verify_replica_envelope", "LamportClock",
    "registry_confirmation_envelope", "validate_registry_confirmation_envelope",
]

from .organism import (
    RegistryPolicy, RegionObservation, RegionRecord, SubstitutionLease, RegistryEvent,
    OrganismRegistryReplica, gossip_round,
)

from .persistence import SQLiteOrganismStore
from .event_envelope import registry_event_envelope, validate_registry_event_envelope

from .identity import ReplicaIdentity, verify_replica_envelope
from .logical_clock import LamportClock
from .event_envelope import registry_confirmation_envelope, validate_registry_confirmation_envelope

from .membership import (
    CONFIRMATION_STATES,
    CONFIRMATION_PENDING,
    CONFIRMATION_CONFIRMED,
    CONFIRMATION_REJECTED,
    CONFIRMATION_EXPIRED,
    CRITICAL_EVENT_TYPES,
    STRUCTURAL_EVENT_TYPES,
    MEMBER_ACTIVE,
    MEMBER_REVOKED,
    MemberEntry,
    MembershipPolicy,
    sign_membership_policy,
    decode_membership_policy_envelope,
)

__all__.extend([
    "PendingChange",
    "CONFIRMATION_STATES", "CONFIRMATION_PENDING", "CONFIRMATION_CONFIRMED",
    "CONFIRMATION_REJECTED", "CONFIRMATION_EXPIRED",
    "CRITICAL_EVENT_TYPES", "STRUCTURAL_EVENT_TYPES",
    "MEMBER_ACTIVE", "MEMBER_REVOKED",
    "MemberEntry", "MembershipPolicy", "sign_membership_policy",
    "decode_membership_policy_envelope",
])

from .organism import PendingChange

# --- Consenso bizantino, DNA, evidência e governança (ramo P0.8b-P1.3) ---
from .byzantine import (
    ConsensusPolicy, Proposal, Vote, QuorumCertificate, RegionalBFTCommittee,
    ViewChangeVote, NewViewCertificate, ByzantineLeaderBehavior, RegionalRoundManager,
    SignedProposal, EquivocationProof, sign_proposal, verify_signed_proposal,
    build_equivocation_proof, verify_equivocation_proof,
)
from .dna import DNAEntry, OrganismDNA
from .evidence import PersistentEvidenceRegistry, proof_from_dict
from .event_envelope import equivocation_proof_envelope, validate_equivocation_proof_envelope

# `GovernancePolicy` é a política de membros/quoruns de `governance.py`.
# `MembershipPolicy` (importada acima, de `membership.py`) é a declaração
# assinada de réplicas do registro — conceitos distintos com nomes distintos.
from .governance import (
    MemberRecord, GovernancePolicy, MembershipLedger, GovernedAction,
    GovernanceEngine, PartitionedVotingNetwork,
    policy_signing_bytes, sign_policy, verify_policy_signature,
)
from .governance_persistence import (
    SQLiteGovernanceStore, PersistentGovernanceEngine, policy_to_dict, policy_from_dict,
)
from .joint_consensus import JointReconfiguration, JointConsensusManager

# --- Votos assinados, anti-entropia e sincronização NCAP (ramo P0.8c / P1.4-P1.8) ---
from .joint_vote import joint_vote_envelope, validate_joint_vote_envelope
from .anti_entropy import (
    PendingReconfigurationSummary, AntiEntropyPlan, AntiEntropyResult, JointAntiEntropy,
)
from .anti_entropy_ncap import (
    create_summary_envelope, validate_sync_envelope, create_request_from_summary,
    create_response_from_request, ingest_response, NCAPAntiEntropySession,
)

__all__.extend([
    "ConsensusPolicy", "Proposal", "Vote", "QuorumCertificate", "RegionalBFTCommittee",
    "DNAEntry", "OrganismDNA",
    "ViewChangeVote", "NewViewCertificate", "ByzantineLeaderBehavior", "RegionalRoundManager",
    "SignedProposal", "EquivocationProof", "sign_proposal", "verify_signed_proposal",
    "build_equivocation_proof", "verify_equivocation_proof",
    "PersistentEvidenceRegistry", "proof_from_dict",
    "equivocation_proof_envelope", "validate_equivocation_proof_envelope",
    "MemberRecord", "GovernancePolicy", "MembershipLedger", "GovernedAction",
    "GovernanceEngine", "PartitionedVotingNetwork",
    "policy_signing_bytes", "sign_policy", "verify_policy_signature",
    "SQLiteGovernanceStore", "PersistentGovernanceEngine", "policy_to_dict", "policy_from_dict",
    "JointReconfiguration", "JointConsensusManager",
    "joint_vote_envelope", "validate_joint_vote_envelope",
    "PendingReconfigurationSummary", "AntiEntropyPlan", "AntiEntropyResult", "JointAntiEntropy",
    "create_summary_envelope", "validate_sync_envelope", "create_request_from_summary",
    "create_response_from_request", "ingest_response", "NCAPAntiEntropySession",
])

# --- Limites de snapshot, métricas e API operacional (ramo P2.0-P2.2) ---
from .snapshot_limits import (
    SnapshotStorageLimits, SnapshotLimitExceeded,
    estimate_snapshot_bytes, reserve_snapshot_capacity,
)
from .operational_api import (
    HealthThresholds, snapshot_utilization, snapshot_health, liveness, readiness,
    prometheus_snapshot_metrics, make_operational_handler, serve_operational_api,
)

__all__.extend([
    "SnapshotStorageLimits", "SnapshotLimitExceeded",
    "estimate_snapshot_bytes", "reserve_snapshot_capacity",
    "HealthThresholds", "snapshot_utilization", "snapshot_health",
    "liveness", "readiness", "prometheus_snapshot_metrics",
    "make_operational_handler", "serve_operational_api",
])
