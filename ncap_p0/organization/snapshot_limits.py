from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SnapshotStorageLimits:
    max_active_snapshots: int = 128
    max_items_per_snapshot: int = 10000
    max_total_items: int = 100000
    max_total_estimated_bytes: int = 64 * 1024 * 1024

    def __post_init__(self) -> None:
        values = (
            self.max_active_snapshots,
            self.max_items_per_snapshot,
            self.max_total_items,
            self.max_total_estimated_bytes,
        )
        if any(not isinstance(value, int) or value < 1 for value in values):
            raise ValueError("snapshot storage limits must be positive integers")


class SnapshotLimitExceeded(ValueError):
    pass


def estimate_snapshot_bytes(items: list[dict]) -> int:
    # Conservative UTF-8 payload estimate plus row/index overhead.
    return sum(
        len(item["action_id"].encode("utf-8"))
        + len(item["message_id"].encode("utf-8"))
        + 96
        for item in items
    )


def reserve_snapshot_capacity(store, limits: SnapshotStorageLimits,
                              item_count: int, estimated_bytes: int) -> dict:
    if item_count > limits.max_items_per_snapshot:
        store.increment_snapshot_metric("rejected_item_limit_total")
        raise SnapshotLimitExceeded("snapshot exceeds per-snapshot item limit")
    if estimated_bytes > limits.max_total_estimated_bytes:
        store.increment_snapshot_metric("rejected_byte_limit_total")
        raise SnapshotLimitExceeded("snapshot exceeds total byte capacity")
    usage = store.snapshot_storage_usage()
    remove_snapshots = max(0, usage["snapshots"] + 1 - limits.max_active_snapshots)
    free_items = max(0, usage["items"] + item_count - limits.max_total_items)
    free_bytes = max(0, usage["bytes"] + estimated_bytes - limits.max_total_estimated_bytes)
    evicted = {"snapshots": 0, "items": 0, "bytes": 0}
    if remove_snapshots or free_items or free_bytes:
        evicted = store.evict_lru_snapshots(
            snapshots_to_remove=remove_snapshots,
            items_to_free=free_items,
            bytes_to_free=free_bytes,
        )
    usage = store.snapshot_storage_usage()
    if usage["snapshots"] + 1 > limits.max_active_snapshots:
        store.increment_snapshot_metric("rejected_snapshot_limit_total")
        raise SnapshotLimitExceeded("active snapshot capacity exhausted")
    if usage["items"] + item_count > limits.max_total_items:
        store.increment_snapshot_metric("rejected_total_item_limit_total")
        raise SnapshotLimitExceeded("total snapshot item capacity exhausted")
    if usage["bytes"] + estimated_bytes > limits.max_total_estimated_bytes:
        store.increment_snapshot_metric("rejected_byte_limit_total")
        raise SnapshotLimitExceeded("total snapshot byte capacity exhausted")
    return evicted
