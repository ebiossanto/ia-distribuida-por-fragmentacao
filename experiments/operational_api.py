import json,sqlite3
from ncap_p0.organization import *
connection=sqlite3.connect(':memory:');store=SQLiteGovernanceStore(connection);limits=SnapshotStorageLimits(max_active_snapshots=10,max_items_per_snapshot=100,max_total_items=100,max_total_estimated_bytes=10000)
items=[{'action_id':'action-demo','message_id':f'message-{i}'} for i in range(75)];store.create_anti_entropy_snapshot(snapshot_id='snapshot-demo',request_message_id='request-demo',correlation_id='corr-demo',signer_id='replica-demo',snapshot_digest='digest-demo',batch_size=16,items=items,created_at='2026-01-01T00:00:00Z',expires_at='2027-01-01T00:00:00Z',estimated_bytes=7500)
print(json.dumps({'health':snapshot_health(store,limits),'prometheus':prometheus_snapshot_metrics(store,limits)},indent=2));connection.close()
