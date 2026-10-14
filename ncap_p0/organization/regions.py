from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Dict, Iterable, List, Sequence, Tuple

from .models import Group, Region, clamp01


@dataclass
class RegionFormationConfig:
    min_groups: int = 2
    max_groups: int = 8
    affinity_threshold: float = 0.52
    domain_weight: float = 0.55
    location_weight: float = 0.20
    resource_weight: float = 0.15
    cohesion_weight: float = 0.10
    secondary_threshold: float = 0.35
    active_health_threshold: float = 0.55
    replication_factor: int = 2


@dataclass
class RegionEvolutionConfig:
    split_min_groups: int = 4
    split_domain_threshold: float = 0.55
    split_separation_threshold: float = 0.30
    merge_affinity_threshold: float = 0.72
    merge_max_groups: int = 10
    minimum_result_groups: int = 2


@dataclass
class RegionEvent:
    event_type: str
    source_region_ids: List[str]
    result_region_ids: List[str]
    reason: str
    metrics: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "source_region_ids": self.source_region_ids,
            "result_region_ids": self.result_region_ids,
            "reason": self.reason,
            "metrics": self.metrics,
        }


def _cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
    keys = set(a) | set(b)
    dot = sum(a.get(k, 0.0) * b.get(k, 0.0) for k in keys)
    na = sum(a.get(k, 0.0) ** 2 for k in keys) ** 0.5
    nb = sum(b.get(k, 0.0) ** 2 for k in keys) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def group_affinity(a: Group, b: Group, cfg: RegionFormationConfig) -> float:
    domain = _cosine(a.competence, b.competence)
    location = len(set(a.locations) & set(b.locations)) / max(1, len(set(a.locations) | set(b.locations)))
    resource = 1.0 - abs(a.resource_capacity - b.resource_capacity)
    cohesion = (a.cohesion + b.cohesion) / 2.0
    return clamp01(
        cfg.domain_weight * domain
        + cfg.location_weight * location
        + cfg.resource_weight * resource
        + cfg.cohesion_weight * cohesion
    )


def _region_health(groups: Sequence[Group]) -> Dict[str, float]:
    domains = {d for g in groups for d in g.competence}
    redundancy = max((sum(g.redundancy.get(d, 0) for g in groups) for d in domains), default=0)
    target_redundancy = max(2, len(groups) * 2)
    return {
        "availability": clamp01(sum(g.resource_capacity for g in groups) / len(groups)),
        "redundancy": clamp01(redundancy / target_redundancy),
        "stability": clamp01(sum(g.cohesion for g in groups) / len(groups)),
    }


def build_region(
    region_id: str,
    organism_id: str,
    groups: Sequence[Group],
    cfg: RegionFormationConfig,
    *,
    version: int = 1,
    forced_state: str | None = None,
) -> Region:
    if not groups:
        raise ValueError("cannot build a region without groups")
    domains = sorted({d for g in groups for d in g.competence})
    weights = [max(0.01, g.resource_capacity * max(0.01, g.cohesion)) for g in groups]
    weight_sum = sum(weights)
    competence = {
        d: clamp01(sum(g.competence.get(d, 0.0) * w for g, w in zip(groups, weights)) / weight_sum)
        for d in domains
    }
    primary = max(competence, key=competence.get)
    secondary = sorted(
        (d for d, score in competence.items() if d != primary and score >= cfg.secondary_threshold),
        key=lambda d: (-competence[d], d),
    )
    locations = {location for g in groups for location in g.locations}
    health = _region_health(groups)
    active = len(groups) >= cfg.min_groups and health["availability"] >= cfg.active_health_threshold
    state = forced_state or ("ACTIVE" if active else "CANDIDATE")
    ranked = sorted(groups, key=lambda g: (g.cohesion * g.resource_capacity, g.group_id), reverse=True)
    replication = min(cfg.replication_factor, len(groups))
    return Region(
        region_id=region_id,
        organism_id=organism_id,
        group_ids=sorted(g.group_id for g in groups),
        primary_domain=primary,
        secondary_domains=secondary,
        competence=competence,
        resource_capacity={
            "aggregate": clamp01(sum(g.resource_capacity for g in groups) / len(groups)),
            "communication": clamp01(sum(g.cohesion for g in groups) / len(groups)),
        },
        environmental_context={f"location:{name}": 1.0 for name in sorted(locations)} or {"location:unknown": 1.0},
        plasticity={"budget": 0.20, "stability": health["stability"]},
        health=health,
        topology={
            "coordinators": [g.group_id for g in ranked[:replication]],
            "gateway_groups": [g.group_id for g in ranked[:replication]],
            "replication_factor": max(1, replication),
        },
        state=state,
        version=version,
    )


def form_regions(
    groups: Iterable[Group],
    organism_id: str = "organism-lab",
    cfg: RegionFormationConfig | None = None,
) -> List[Region]:
    cfg = cfg or RegionFormationConfig()
    remaining = {g.group_id: g for g in groups if g.state in {"ACTIVE", "FORMING"}}
    regions: List[Region] = []
    index = 1
    while remaining:
        seed = max(remaining.values(), key=lambda g: (g.resource_capacity * g.cohesion, g.group_id))
        members = [seed]
        remaining.pop(seed.group_id)
        while remaining and len(members) < cfg.max_groups:
            candidates: List[Tuple[float, Group]] = []
            for candidate in remaining.values():
                mean_affinity = sum(group_affinity(candidate, member, cfg) for member in members) / len(members)
                candidates.append((mean_affinity, candidate))
            score, candidate = max(candidates, key=lambda item: (item[0], item[1].group_id))
            if score < cfg.affinity_threshold:
                break
            members.append(candidate)
            remaining.pop(candidate.group_id)
        slug = max(
            {d for g in members for d in g.competence},
            key=lambda d: sum(g.competence.get(d, 0.0) for g in members),
        )
        region = build_region(f"region-{slug}-{index:03d}", organism_id, members, cfg)
        regions.append(region)
        index += 1
    return regions


def region_affinity(a: Region, b: Region) -> float:
    domain = _cosine(a.competence, b.competence)
    context = _cosine(a.environmental_context, b.environmental_context)
    resources = 1.0 - abs(a.resource_capacity.get("aggregate", 0.0) - b.resource_capacity.get("aggregate", 0.0))
    health = (a.health.get("availability", 0.0) + b.health.get("availability", 0.0)) / 2.0
    return clamp01(0.60 * domain + 0.15 * context + 0.15 * resources + 0.10 * health)


def split_region(
    region: Region,
    group_index: Dict[str, Group],
    formation_cfg: RegionFormationConfig | None = None,
    evolution_cfg: RegionEvolutionConfig | None = None,
) -> tuple[List[Region], RegionEvent | None]:
    fcfg = formation_cfg or RegionFormationConfig()
    ecfg = evolution_cfg or RegionEvolutionConfig()
    groups = [group_index[group_id] for group_id in region.group_ids]
    if len(groups) < ecfg.split_min_groups:
        return [region], None
    totals: Dict[str, float] = {}
    for group in groups:
        for domain, score in group.competence.items():
            totals[domain] = totals.get(domain, 0.0) + score
    ranked_domains = sorted(totals, key=lambda d: (-totals[d], d))
    if len(ranked_domains) < 2:
        return [region], None
    left_domain, right_domain = ranked_domains[:2]
    left: List[Group] = []
    right: List[Group] = []
    margins: List[float] = []
    for group in groups:
        ls = group.competence.get(left_domain, 0.0)
        rs = group.competence.get(right_domain, 0.0)
        margins.append(abs(ls - rs))
        (left if ls >= rs else right).append(group)
    separation = sum(margins) / len(margins)
    left_strength = sum(g.competence.get(left_domain, 0.0) for g in left) / max(1, len(left))
    right_strength = sum(g.competence.get(right_domain, 0.0) for g in right) / max(1, len(right))
    if (
        len(left) < ecfg.minimum_result_groups
        or len(right) < ecfg.minimum_result_groups
        or min(left_strength, right_strength) < ecfg.split_domain_threshold
        or separation < ecfg.split_separation_threshold
    ):
        return [region], None
    first = build_region(
        f"{region.region_id}-a", region.organism_id, left, fcfg,
        version=region.version + 1, forced_state="ACTIVE",
    )
    second = build_region(
        f"{region.region_id}-b", region.organism_id, right, fcfg,
        version=region.version + 1, forced_state="ACTIVE",
    )
    event = RegionEvent(
        "REGION_SPLIT", [region.region_id], [first.region_id, second.region_id],
        "persistent_domain_bimodality",
        {"separation": separation, "left_strength": left_strength, "right_strength": right_strength},
    )
    return [first, second], event


def merge_regions(
    regions: Sequence[Region],
    group_index: Dict[str, Group],
    formation_cfg: RegionFormationConfig | None = None,
    evolution_cfg: RegionEvolutionConfig | None = None,
) -> tuple[List[Region], List[RegionEvent]]:
    fcfg = formation_cfg or RegionFormationConfig()
    ecfg = evolution_cfg or RegionEvolutionConfig()
    current = list(regions)
    events: List[RegionEvent] = []
    while True:
        candidates = []
        for a, b in combinations(current, 2):
            if a.organism_id != b.organism_id:
                continue
            total_groups = len(set(a.group_ids) | set(b.group_ids))
            score = region_affinity(a, b)
            if total_groups <= ecfg.merge_max_groups and score >= ecfg.merge_affinity_threshold:
                candidates.append((score, a, b))
        if not candidates:
            break
        score, a, b = max(candidates, key=lambda item: (item[0], item[1].region_id, item[2].region_id))
        group_ids = sorted(set(a.group_ids) | set(b.group_ids))
        groups = [group_index[group_id] for group_id in group_ids]
        merged_id = f"region-merged-{len(events)+1:03d}"
        merged = build_region(
            merged_id, a.organism_id, groups, fcfg,
            version=max(a.version, b.version) + 1, forced_state="ACTIVE",
        )
        current = [r for r in current if r.region_id not in {a.region_id, b.region_id}] + [merged]
        events.append(RegionEvent(
            "REGION_MERGE", [a.region_id, b.region_id], [merged.region_id],
            "high_functional_affinity", {"affinity": score},
        ))
    return sorted(current, key=lambda r: r.region_id), events
