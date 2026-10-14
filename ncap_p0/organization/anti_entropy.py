from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Iterable, List, Set


@dataclass(frozen=True)
class PendingReconfigurationSummary:
    action_id: str
    organism_id: str
    old_version: int
    new_version: int
    new_policy_digest: str
    state: str
    message_ids: frozenset[str]


@dataclass
class AntiEntropyPlan:
    action_id: str
    compatible: bool
    missing_locally: Set[str] = field(default_factory=set)
    missing_remotely: Set[str] = field(default_factory=set)
    conflict_reason: str | None = None


@dataclass
class AntiEntropyResult:
    plans: List[AntiEntropyPlan]
    imported_left: int = 0
    imported_right: int = 0

    @property
    def conflicts(self) -> List[AntiEntropyPlan]:
        return [plan for plan in self.plans if not plan.compatible]


class JointAntiEntropy:
    """Set reconciliation for pending joint votes, keyed by NCAP message_id."""

    @staticmethod
    def summaries(manager) -> Dict[str, PendingReconfigurationSummary]:
        summaries = {}
        for action_id, joint in manager.pending.items():
            message_ids = frozenset(
                envelope["message_id"] for envelope in joint.signed_envelopes.values()
            )
            summaries[action_id] = PendingReconfigurationSummary(
                action_id=action_id,
                organism_id=manager.organism_id,
                old_version=joint.old_policy.version,
                new_version=joint.new_policy.version,
                new_policy_digest=joint.new_policy.digest,
                state=joint.action.state,
                message_ids=message_ids,
            )
        return summaries

    @classmethod
    def compare(cls, left, right) -> List[AntiEntropyPlan]:
        left_summaries = cls.summaries(left)
        right_summaries = cls.summaries(right)
        plans = []
        for action_id in sorted(set(left_summaries) & set(right_summaries)):
            a, b = left_summaries[action_id], right_summaries[action_id]
            if a.organism_id != b.organism_id:
                plans.append(AntiEntropyPlan(action_id, False,
                    conflict_reason="organism mismatch"))
                continue
            identity_a = (a.old_version, a.new_version, a.new_policy_digest)
            identity_b = (b.old_version, b.new_version, b.new_policy_digest)
            if identity_a != identity_b:
                plans.append(AntiEntropyPlan(action_id, False,
                    conflict_reason="candidate policy divergence"))
                continue
            plans.append(AntiEntropyPlan(
                action_id, True,
                missing_locally=set(b.message_ids - a.message_ids),
                missing_remotely=set(a.message_ids - b.message_ids),
            ))
        return plans

    @staticmethod
    def _envelopes_by_id(manager, action_id: str) -> Dict[str, dict]:
        joint = manager.pending[action_id]
        return {envelope["message_id"]: envelope
                for envelope in joint.signed_envelopes.values()}

    @classmethod
    def synchronize(cls, left, right, now: datetime) -> AntiEntropyResult:
        plans = cls.compare(left, right)
        result = AntiEntropyResult(plans)
        for plan in plans:
            if not plan.compatible:
                continue
            left_envelopes = cls._envelopes_by_id(left, plan.action_id)
            right_envelopes = cls._envelopes_by_id(right, plan.action_id)
            for message_id in sorted(plan.missing_locally):
                left.ingest_vote_envelope(right_envelopes[message_id], now)
                result.imported_left += 1
            for message_id in sorted(plan.missing_remotely):
                right.ingest_vote_envelope(left_envelopes[message_id], now)
                result.imported_right += 1
        return result
