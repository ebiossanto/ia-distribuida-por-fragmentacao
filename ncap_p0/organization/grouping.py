from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Dict, Iterable, List

from .models import CellProfile, Group


@dataclass
class GroupFormationConfig:
    min_size: int = 3
    max_size: int = 12
    affinity_threshold: float = 0.48
    similarity_weight: float = 0.30
    complementarity_weight: float = 0.20
    proximity_weight: float = 0.25
    resource_weight: float = 0.15
    input_weight: float = 0.10


def _cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
    keys = set(a) | set(b)
    dot = sum(a.get(k, 0.0) * b.get(k, 0.0) for k in keys)
    na = sum(a.get(k, 0.0) ** 2 for k in keys) ** 0.5
    nb = sum(b.get(k, 0.0) ** 2 for k in keys) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def affinity(a: CellProfile, b: CellProfile, cfg: GroupFormationConfig) -> float:
    similarity = _cosine(a.competences.scores, b.competences.scores)
    domains = set(a.competences.scores) | set(b.competences.scores)
    complementarity = sum(abs(a.competences.score(d) - b.competences.score(d)) for d in domains) / max(1, len(domains))
    if a.location == b.location:
        proximity = 1.0
    else:
        costs = [x for x in (a.neighbors.get(b.cell_id), b.neighbors.get(a.cell_id)) if x is not None]
        proximity = 1.0 - min(costs) if costs else 0.0
    resource_fit = 1.0 - abs(a.resources.availability() - b.resources.availability())
    input_overlap = len(a.inputs & b.inputs) / max(1, len(a.inputs | b.inputs))
    return (
        cfg.similarity_weight * similarity
        + cfg.complementarity_weight * complementarity
        + cfg.proximity_weight * proximity
        + cfg.resource_weight * resource_fit
        + cfg.input_weight * input_overlap
    )


def _summarize(group_id: str, members: List[CellProfile], pair_scores: List[float]) -> Group:
    domains = sorted({d for c in members for d in c.competences.scores})
    competence = {d: sum(c.competences.score(d) for c in members) / len(members) for d in domains}
    redundancy = {d: sum(c.competences.score(d) >= 0.45 for c in members) for d in domains}
    primary = max(competence, key=competence.get) if competence else "general"
    return Group(
        group_id=group_id,
        member_ids=sorted(c.cell_id for c in members),
        primary_domain=primary,
        competence=competence,
        redundancy=redundancy,
        locations=sorted({c.location for c in members}),
        cohesion=sum(pair_scores) / len(pair_scores) if pair_scores else 1.0,
        resource_capacity=sum(c.resources.availability() for c in members) / len(members),
        state="ACTIVE" if len(members) >= 3 else "FORMING",
    )


def form_groups(cells: Iterable[CellProfile], cfg: GroupFormationConfig | None = None) -> List[Group]:
    cfg = cfg or GroupFormationConfig()
    remaining = {c.cell_id: c for c in cells}
    groups: List[Group] = []
    group_index = 1
    while remaining:
        seed = max(remaining.values(), key=lambda c: (c.resources.availability(), c.cell_id))
        members = [seed]
        remaining.pop(seed.cell_id)
        pair_scores: List[float] = []
        while remaining and len(members) < cfg.max_size:
            candidates = []
            for candidate in remaining.values():
                scores = [affinity(candidate, member, cfg) for member in members]
                candidates.append((sum(scores) / len(scores), candidate, scores))
            score, candidate, scores = max(candidates, key=lambda item: (item[0], item[1].cell_id))
            if score < cfg.affinity_threshold:
                break
            members.append(candidate)
            pair_scores.extend(scores)
            remaining.pop(candidate.cell_id)
        group = _summarize(f"group-{group_index:03d}", members, pair_scores)
        for cell in members:
            cell.group_id = group.group_id
        groups.append(group)
        group_index += 1
    return groups
