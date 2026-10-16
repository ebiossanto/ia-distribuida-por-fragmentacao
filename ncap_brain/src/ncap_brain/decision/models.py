"""Decision models for the Jev/Laya layer (typed, calibrated System-1)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class DecisionResult:
    """Result of one typed decision head.

    ``answer`` is ``None`` when the head abstained (confidence below the
    configured threshold): an abstention is NOT a negative answer.
    """

    question_id: str
    answer: Any  # label (choice), bool (noul) or int (score); None = abstention
    probabilities: Dict[str, float]
    confidence: float = 0.0
    model_dir: str = ""
    raw: Any = None

    def abstained(self) -> bool:
        return self.answer is None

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

    def get(self, question_id: str) -> Any:
        r = self.results.get(question_id)
        return None if r is None else r.answer

    def decided(self) -> bool:
        """True when at least one question got a non-abstained answer."""
        return any(not r.abstained() for r in self.results.values())

    def safe(self) -> bool:
        """Fail-open: no result (or abstention) does not mean 'unsafe'."""
        r = self.results.get("plan_safe")
        if r is None or r.abstained():
            return True
        return r.boolean()

    def needs_human(self) -> bool:
        r = self.results.get("needs_human")
        if r is None or r.abstained():
            return False
        return r.boolean()

    def actuation(self) -> str:
        r = self.results.get("actuation")
        if r is None or r.abstained():
            return "none"
        return str(r.answer)

    def scope(self) -> str:
        r = self.results.get("scope")
        if r is None or r.abstained():
            return "self"
        return str(r.answer)

    def min_confidence(self) -> float:
        vals = [r.confidence for r in self.results.values()]
        return min(vals) if vals else 1.0
