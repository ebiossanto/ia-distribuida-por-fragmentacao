from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from ncap_p0.organization import (
    Group, RegionFormationConfig, OrganismRegistryReplica, RegistryPolicy,
    build_region, gossip_round, registry_event_envelope,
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

    # P0.8: a concessão nasce PENDING. Só o quorum de confirmação abre a tranca estrutural.
    for replica in replicas:
        for other in replicas:
            replica.trust_replica(other.replica_id, other.identity.public_key_bytes)
    event = replicas[2].events[-1]
    envelope = registry_event_envelope(
        source=replicas[2].replica_id, organism_id=replicas[2].organism_id,
        event=event, identity=replicas[2].identity, now=now + timedelta(seconds=5))
    replicas[1].ingest_event_envelope(envelope, now + timedelta(seconds=5))
    vote = replicas[1].create_confirmation(event, replicas[2].replica_id, now + timedelta(seconds=5))
    confirmed = replicas[2].ingest_confirmation(vote, now + timedelta(seconds=5))
    status = replicas[2].confirmation_status(event.event_id, now + timedelta(seconds=5))

    print(json.dumps({
        "map_versions": {r.replica_id: r.map_version() for r in replicas},
        "region_states": {rid: rec.region.state for rid, rec in replicas[2].records.items()},
        "substitution": (lease.__dict__ if lease else None),
        "confirmation": {"quorum": status["quorum"], "count": status["count"],
                         "state": status["state"], "confirmed": confirmed},
        "lease_status_after_vote": replicas[2].leases[lease.lease_id].status if lease else None,
        "route": replicas[2].route_for("region-vision", now + timedelta(seconds=5)),
        "events": [e.__dict__ for e in replicas[2].events],
    }, indent=2))


if __name__ == "__main__":
    main()
