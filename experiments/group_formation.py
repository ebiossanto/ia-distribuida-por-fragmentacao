from __future__ import annotations

import json
import random
from ncap_p0.organization import CellProfile, CompetenceVector, ResourceProfile, GroupFormationConfig, form_groups


def build_cells(seed: int = 42) -> list[CellProfile]:
    rng = random.Random(seed)
    domains = ["vision", "audio", "spatial", "logic"]
    cells = []
    for i in range(32):
        domain = domains[i % len(domains)]
        scores = {d: rng.uniform(0.05, 0.30) for d in domains}
        scores[domain] = rng.uniform(0.65, 0.95)
        location = f"node-{i // 8}"
        cells.append(CellProfile(
            cell_id=f"cell-{i:03d}", location=location,
            competences=CompetenceVector(scores),
            resources=ResourceProfile(rng.random(), rng.random(), rng.random(), rng.random(), rng.uniform(0, .3)),
            inputs={domain, "telemetry"},
        ))
    for a in cells:
        for b in cells:
            if a is not b and a.location == b.location:
                a.neighbors[b.cell_id] = rng.uniform(0.02, 0.15)
    return cells


def main() -> None:
    cells = build_cells()
    groups = form_groups(cells, GroupFormationConfig(affinity_threshold=.50, max_size=8))
    print(json.dumps({"cells": len(cells), "groups": [g.to_dict() for g in groups]}, indent=2))


if __name__ == "__main__":
    main()
