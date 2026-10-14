from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from ncap_p0.organization.models import CellProfile, clamp01


@dataclass
class EnvironmentObservation:
    window_id: str
    stimuli: Dict[str, float]
    resources: Dict[str, float]
    reliability: float
    sample_count: int


@dataclass
class AdaptationPolicy:
    evidence_windows: int = 5
    minimum_reliability: float = 0.65
    promotion_threshold: float = 0.70
    demotion_threshold: float = 0.25
    max_delta_per_cycle: float = 0.03
    reserve_general_capacity: float = 0.20


@dataclass
class AdaptationController:
    policy: AdaptationPolicy = field(default_factory=AdaptationPolicy)
    history: List[EnvironmentObservation] = field(default_factory=list)

    def observe(self, observation: EnvironmentObservation) -> None:
        if observation.sample_count < 1:
            raise ValueError("observation requires samples")
        if not 0 <= observation.reliability <= 1:
            raise ValueError("reliability must be normalized")
        self.history.append(observation)
        self.history = self.history[-self.policy.evidence_windows:]

    def proposal(self, cells: List[CellProfile]) -> dict:
        valid = [o for o in self.history if o.reliability >= self.policy.minimum_reliability]
        if len(valid) < self.policy.evidence_windows:
            return {"decision": "HOLD", "reason": "insufficient_evidence", "changes": []}
        domains = sorted({d for o in valid for d in o.stimuli})
        pressure = {d: sum(o.stimuli.get(d, 0.0) * o.reliability for o in valid) / sum(o.reliability for o in valid) for d in domains}
        target = max(pressure, key=pressure.get)
        changes = []
        for cell in cells:
            current = cell.competences.score(target)
            if pressure[target] >= self.policy.promotion_threshold and cell.adaptation_budget > 0:
                delta = min(self.policy.max_delta_per_cycle, cell.adaptation_budget)
                changes.append({"cell_id": cell.cell_id, "domain": target, "from": current, "to": clamp01(current + delta), "delta": delta})
        return {"decision": "PROPOSE", "target_domain": target, "pressure": pressure, "changes": changes, "requires_validation": True}

    def apply(self, proposal: dict, cells: List[CellProfile], validation_score: float) -> dict:
        if proposal.get("decision") != "PROPOSE":
            return {"decision": "NOOP"}
        if validation_score < self.policy.minimum_reliability:
            return {"decision": "ROLLBACK", "reason": "validation_failed"}
        index = {c.cell_id: c for c in cells}
        for change in proposal["changes"]:
            cell = index[change["cell_id"]]
            cell.competences.scores[change["domain"]] = change["to"]
            cell.adaptation_budget = clamp01(cell.adaptation_budget - change["delta"])
        return {"decision": "COMMIT", "changes_applied": len(proposal["changes"])}
