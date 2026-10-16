"""Decision models for the Jev/Laya layer (typed, calibrated System-1)."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict

@dataclass
class DecisionResult:
    """Result of one typed decision head."""
    question_id: str
    answer: Any  # typically label string, noul -> bool, score -> int
    probabilities: Dict[str, float]
    confidence: float = 0.0
    model_dir: str = ""
    raw: Any = None

    def boolean(self) -> bool:
        v = self.answer
        if isinstance(v, bool):
            return v
        s = str(v).lower()
        return s in ("true", "1", "yes", "on")

@dataclass
class DecisionPack:
    state: str
    model_dir: str
    results: Dict[str, DecisionResult] = field(default_factory=dict)

    def safe(self) -> bool:
        r = self.results.get("plan_safe")
        return True if r is None else r.boolean()

    def needs_human(self) -> bool:
        r = self.results.get("needs_human")
        return False if r is None else r.boolean()

    def actuation(self) -> str:
        r = self.results.get("actuation")
        return str(r.answer) if r else "none"

    def scope(self) -> str:
        r = self.results.get("scope")
        return str(r.answer) if r else "self"

    def min_confidence(self) -> float:
        vals = [r.confidence for r in self.results.values()]
        return min(vals) if vals else 1.0
