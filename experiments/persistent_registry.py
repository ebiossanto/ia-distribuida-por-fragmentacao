from datetime import datetime, timezone
import json
import tempfile
from pathlib import Path

from ncap_p0.organization import Group, RegionFormationConfig, SQLiteOrganismStore, OrganismRegistryReplica, build_region

now=datetime(2026,1,1,tzinfo=timezone.utc)
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"registry.sqlite3"
    store=SQLiteOrganismStore(path)
    registry=OrganismRegistryReplica("replica-a","organism-demo",store=store)
    group=Group("group-v",["a","b","c"],"vision",{"vision":.9},{"vision":3},["node"],.8,.8,"ACTIVE")
    registry.publish_region(build_region("region-vision","organism-demo",[group],RegionFormationConfig(min_groups=1)),now)
    envelopes=registry.pending_event_envelopes(); version=registry.map_version(); store.close()
    store=SQLiteOrganismStore(path)
    restored=OrganismRegistryReplica("replica-a","organism-demo",store=store)
    print(json.dumps({"restored":restored.map_version()==version,"map_version":version,"regions":sorted(restored.records),"event_type":envelopes[0]["message_type"],"outbox_pending":store.counts()["outbox_pending"]},indent=2))
    store.close()
