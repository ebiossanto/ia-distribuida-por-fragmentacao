from datetime import datetime, timedelta, timezone
import json

from ncap_p0.organization import OrganismRegistryReplica
from ncap_p0.organization.event_envelope import registry_event_envelope

now=datetime(2026,1,1,tzinfo=timezone.utc)
replicas=[OrganismRegistryReplica(f"replica-{x}","organism-demo",confirmation_quorum=3) for x in "abc"]
for receiver in replicas:
    for sender in replicas:
        receiver.trust_replica(sender.replica_id,sender.identity.public_key_bytes)
a,b,c=replicas
event=a._event("REGION_DEGRADED",now,region_id="region-vision")
envelope=registry_event_envelope(source=a.replica_id,organism_id=a.organism_id,event=event,identity=a.identity,now=now)
event_b=b.ingest_event_envelope(envelope,now+timedelta(seconds=1))
event_c=c.ingest_event_envelope(envelope,now+timedelta(seconds=1))
confirm_b=b.create_confirmation(event_b,a.replica_id,now+timedelta(seconds=2))
confirm_c=c.create_confirmation(event_c,a.replica_id,now+timedelta(seconds=2))
a.ingest_confirmation(confirm_b,now+timedelta(seconds=3))
a.ingest_confirmation(confirm_c,now+timedelta(seconds=3))
print(json.dumps({"event_id":event.event_id,"event_clock":event.logical_clock,"replica_clocks":{r.replica_id:r.clock.value for r in replicas},"identity_fingerprints":{r.replica_id:r.identity.key_id for r in replicas},"confirmation":a.confirmation_status(event.event_id)},indent=2))
