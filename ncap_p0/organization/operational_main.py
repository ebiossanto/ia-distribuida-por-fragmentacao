from __future__ import annotations
import os, sqlite3
from .governance_persistence import SQLiteGovernanceStore
from .operational_api import HealthThresholds, serve_operational_api
from .snapshot_limits import SnapshotStorageLimits

def main() -> None:
    connection = sqlite3.connect(os.environ.get("NCAP_DB_PATH", "/data/governance.db"), check_same_thread=False)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    store = SQLiteGovernanceStore(connection)
    limits = SnapshotStorageLimits(
        max_active_snapshots=int(os.environ.get("NCAP_MAX_ACTIVE_SNAPSHOTS", 128)),
        max_items_per_snapshot=int(os.environ.get("NCAP_MAX_ITEMS_PER_SNAPSHOT", 10000)),
        max_total_items=int(os.environ.get("NCAP_MAX_TOTAL_ITEMS", 100000)),
        max_total_estimated_bytes=int(os.environ.get("NCAP_MAX_TOTAL_BYTES", 67108864)),
    )
    thresholds = HealthThresholds(float(os.environ.get("NCAP_DEGRADED_RATIO", .70)), float(os.environ.get("NCAP_CRITICAL_RATIO", .90)))
    serve_operational_api(store, limits, os.environ.get("NCAP_OPERATIONAL_HOST", "0.0.0.0"), int(os.environ.get("NCAP_OPERATIONAL_PORT", 9108)), thresholds)
if __name__ == "__main__": main()
