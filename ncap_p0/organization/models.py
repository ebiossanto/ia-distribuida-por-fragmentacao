from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Set


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass
class CompetenceVector:
    scores: Dict[str, float]
    confidence: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.scores = {k: clamp01(v) for k, v in self.scores.items()}
        self.confidence = {k: clamp01(v) for k, v in self.confidence.items()}

    def score(self, domain: str) -> float:
        return self.scores.get(domain, 0.0)

    def primary(self) -> str:
        return max(self.scores, key=self.scores.get) if self.scores else "general"


@dataclass
class ResourceProfile:
    compute: float
    memory: float
    energy: float
    network: float
    load: float = 0.0

    def __post_init__(self) -> None:
        for name in ("compute", "memory", "energy", "network", "load"):
            setattr(self, name, clamp01(getattr(self, name)))

    def availability(self) -> float:
        capacity = (self.compute + self.memory + self.energy + self.network) / 4.0
        return clamp01(capacity * (1.0 - self.load))


@dataclass
class CellProfile:
    cell_id: str
    location: str
    competences: CompetenceVector
    resources: ResourceProfile
    inputs: Set[str] = field(default_factory=set)
    neighbors: Dict[str, float] = field(default_factory=dict)  # neighbor -> normalized latency/cost
    group_id: str | None = None
    adaptation_budget: float = 0.15

    def __post_init__(self) -> None:
        self.adaptation_budget = clamp01(self.adaptation_budget)
        self.neighbors = {k: clamp01(v) for k, v in self.neighbors.items()}


@dataclass
class Group:
    group_id: str
    member_ids: List[str]
    primary_domain: str
    competence: Dict[str, float]
    redundancy: Dict[str, int]
    locations: List[str]
    cohesion: float
    resource_capacity: float
    state: str = "FORMING"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Region:
    region_id: str
    organism_id: str
    group_ids: List[str]
    primary_domain: str
    secondary_domains: List[str]
    competence: Dict[str, float]
    resource_capacity: Dict[str, float]
    environmental_context: Dict[str, float]
    plasticity: Dict[str, float]
    health: Dict[str, float]
    topology: Dict[str, object]
    state: str = "CANDIDATE"
    version: int = 1

    def validate(self) -> None:
        if not self.group_ids:
            raise ValueError("region requires at least one group")
        if self.primary_domain not in self.competence:
            raise ValueError("primary domain requires a competence score")
        if self.state not in {"CANDIDATE", "ACTIVE", "DEGRADED", "ADAPTING", "SPLITTING", "MERGING", "RETIRED"}:
            raise ValueError("invalid region state")
        for mapping in (self.competence, self.resource_capacity, self.environmental_context, self.plasticity, self.health):
            if any(not 0.0 <= float(v) <= 1.0 for v in mapping.values()):
                raise ValueError("region normalized values must be in [0, 1]")

    def to_dict(self) -> dict:
        self.validate()
        return asdict(self)
