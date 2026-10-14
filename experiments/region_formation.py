from __future__ import annotations

import json

from experiments.group_formation import build_cells
from ncap_p0.organization import (
    GroupFormationConfig,
    RegionEvolutionConfig,
    RegionFormationConfig,
    form_groups,
    form_regions,
    merge_regions,
    split_region,
)


def main() -> None:
    cells = build_cells(42)
    groups = form_groups(cells, GroupFormationConfig(affinity_threshold=.50, max_size=8))
    region_cfg = RegionFormationConfig(min_groups=2, max_groups=5, affinity_threshold=.56)
    regions = form_regions(groups, "organism-demo", region_cfg)
    group_index = {g.group_id: g for g in groups}
    split_results = []
    split_events = []
    for region in regions:
        result, event = split_region(region, group_index, region_cfg, RegionEvolutionConfig())
        split_results.extend(result)
        if event:
            split_events.append(event.to_dict())
    merged, merge_events = merge_regions(split_results, group_index, region_cfg, RegionEvolutionConfig())
    print(json.dumps({
        "group_count": len(groups),
        "initial_regions": [r.to_dict() for r in regions],
        "split_events": split_events,
        "merge_events": [e.to_dict() for e in merge_events],
        "final_regions": [r.to_dict() for r in merged],
    }, indent=2))


if __name__ == "__main__":
    main()
