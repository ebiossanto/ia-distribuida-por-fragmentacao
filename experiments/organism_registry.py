from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from ncap_p0.organization import (
    Group, RegionFormationConfig, OrganismRegistryReplica, RegistryPolicy,
    build_region, gossip_round,
)


def group(group_id: str, primary: str, competence: dict) -> Group:
    return Group(group_id, [f"{group_id}-c{i}" for i in range(3)], primary, competence,
                 {primary: 3}, ["node-lab"], .82, .78, "ACTIVE")


def main() -> None:
    cfg = RegionFormationConfig(min_groups=1)
    visual = build_region("region-vision", "organism-demo", [
        group("group-v1", "vision", {"vision": .9, "spatial": .5, "logic": .2})
    ], cfg)
    spatial = build_region("region-spatial", "organism-demo", [
        group("group-s1", "spatial", {"vision": .55, "spatial": .86, "logic": .35})
    ], cfg)
    policy = RegistryPolicy(observer_quorum=2, failure_windows=3, substitution_ttl_seconds=20)
    replicas = [OrganismRegistryReplica(f"registry-{name}", "organism-demo", policy) for name in "abc"]
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    replicas[0].publish_region(visual, now)
    replicas[1].publish_region(spatial, now)
    gossip_round(replicas, now)
    for i in range(3):
        for replica in replicas[:2]:
            replica.observe_region("region-vision", .2, .2, .3, .7, now + timedelta(seconds=i))
        gossip_round(replicas, now + timedelta(seconds=i))
    replicas[2].evaluate_health("region-vision", now + timedelta(seconds=4))
    lease = replicas[2].create_substitution("region-vision", now + timedelta(seconds=4))
    gossip_round(replicas, now + timedelta(seconds=5))
    print(json.dumps({
        "map_versions": {r.replica_id: r.map_version() for r in replicas},
        "region_states": {rid: rec.region.state for rid, rec in replicas[2].records.items()},
        "substitution": (lease.__dict__ if lease else None),
        "route": replicas[2].route_for("region-vision", now + timedelta(seconds=5)),
        "events": [e.__dict__ for e in replicas[2].events],
    }, indent=2))


if __name__ == "__main__":
    main()
