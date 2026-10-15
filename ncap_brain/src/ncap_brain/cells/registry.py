"""Cell Registry for ncap_brain - manages cell discovery and health."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set

from ncap_brain.domain.errors import CellNotFoundError, CellUnhealthyError
from ncap_brain.domain.models import CellInfo, RegionInfo


@dataclass
class CellRegistryEntry:
    info: 'CellInfo'
    last_heartbeat: datetime = field(default_factory=datetime.utcnow)
    heartbeat_interval: float = 10.0  # seconds
    missed_heartbeats: int = 0
    status: str = "healthy"  # healthy, degraded, offline
    metadata: Dict = field(default_factory=dict)


class CellRegistry:
    """Registry for managing cell discovery, health, and capabilities."""

    def __init__(
        self,
        heartbeat_timeout: float = 60.0,
        max_missed_heartbeats: int = 6,
        cleanup_interval: float = 30.0,
    ):
        self.cells: Dict[str, CellRegistryEntry] = {}
        self.capability_index: Dict[str, Set[str]] = {}  # capability -> set of cell_ids
        self.region_index: Dict[str, Set[str]] = {}  # region_id -> set of cell_ids

        self.heartbeat_timeout = heartbeat_timeout
        self.max_missed_heartbeats = max_missed_heartbeats
        self.cleanup_interval = cleanup_interval

        self._last_cleanup = time.time()
        self._callbacks = {
            "cell_discovered": [],
            "cell_lost": [],
            "cell_degraded": [],
            "cell_recovered": [],
        }

    def register_cell(self, cell_info: 'CellInfo') -> 'CellInfo':
        """Register a new cell or update existing."""
        now = datetime.utcnow()

        if cell_info.cell_id in self.cells:
            entry = self.cells[cell_info.cell_id]
            entry.info = cell_info
            entry.last_heartbeat = now
            entry.missed_heartbeats = 0
            if entry.status == "offline":
                entry.status = "healthy"
                self._trigger_callback("cell_recovered", cell_info.cell_id)
            elif entry.status == "degraded":
                entry.status = "healthy"
                self._trigger_callback("cell_recovered", cell_info.cell_id)
        else:
            entry = CellRegistryEntry(
                info=cell_info,
                last_heartbeat=now,
            )
            self.cells[cell_info.cell_id] = entry
            self._trigger_callback("cell_discovered", cell_info.cell_id)

        # Update indexes
        self._update_indexes(cell_info.cell_id, cell_info.capabilities, cell_info.metadata.get("region_ids", []))

        return cell_info

    def _update_indexes(self, cell_id: str, capabilities: List[str], region_ids: List[str]):
        # Update capability index
        for cap in capabilities:
            if cap not in self.capability_index:
                self.capability_index[cap] = set()
            self.capability_index[cap].add(cell_id)

        # Update region index
        for region_id in region_ids:
            if region_id not in self.region_index:
                self.region_index[region_id] = set()
            self.region_index[region_id].add(cell_id)

    def unregister_cell(self, cell_id: str) -> bool:
        """Unregister a cell."""
        if cell_id not in self.cells:
            return False

        entry = self.cells.pop(cell_id)
        self._trigger_callback("cell_lost", cell_id)

        # Remove from indexes
        for cap_set in self.capability_index.values():
            cap_set.discard(cell_id)
        for reg_set in self.region_index.values():
            reg_set.discard(cell_id)

        return True

    def heartbeat(self, cell_id: str, metadata: Dict = None) -> bool:
        """Record a heartbeat from a cell."""
        if cell_id not in self.cells:
            return False

        entry = self.cells[cell_id]
        entry.last_heartbeat = datetime.utcnow()
        entry.missed_heartbeats = 0

        if entry.status == "offline":
            entry.status = "healthy"
            self._trigger_callback("cell_recovered", cell_id)
        elif entry.status == "degraded":
            entry.status = "healthy"
            self._trigger_callback("cell_recovered", cell_id)

        if metadata:
            entry.metadata.update(metadata)

        return True

    def get_cell(self, cell_id: str) -> Optional[CellInfo]:
        """Get cell info by ID."""
        entry = self.cells.get(cell_id)
        return entry.info if entry else None

    def get_healthy_cells(self, capability: str = None) -> List[CellInfo]:
        """Get all healthy cells, optionally filtered by capability."""
        cells = []
        for cell_id, entry in self.cells.items():
            if entry.status in ("healthy", "degraded"):
                if capability is None or capability in entry.info.capabilities:
                    cells.append(entry.info)
        return cells

    def get_cells_by_capability(self, capability: str, healthy_only: bool = True) -> List[CellInfo]:
        """Get cells that have a specific capability."""
        cell_ids = self.capability_index.get(capability, set())
        cells = []
        for cell_id in cell_ids:
            entry = self.cells.get(cell_id)
            if entry and (not healthy_only or entry.status in ("healthy", "degraded")):
                cells.append(entry.info)
        return cells

    def get_cells_by_region(self, region_id: str, healthy_only: bool = True) -> List[CellInfo]:
        """Get cells in a specific region."""
        cell_ids = self.region_index.get(region_id, set())
        cells = []
        for cell_id in cell_ids:
            entry = self.cells.get(cell_id)
            if entry and (not healthy_only or entry.status in ("healthy", "degraded")):
                cells.append(entry.info)
        return cells

    def select_best_cell(self, capability: str, region_id: Optional[str] = None) -> Optional[str]:
        """Select the best cell for a capability, optionally in a region."""
        candidates = self.get_cells_by_capability(capability, healthy_only=True)

        if region_id:
            candidates = [c for c in candidates if c.cell_id in self.region_index.get(region_id, set())]

        if not candidates:
            return None

        # Simple selection: first healthy cell
        # Could be enhanced with load balancing, affinity, etc.
        return candidates[0].cell_id

    def cleanup(self) -> int:
        """Remove offline cells. Returns number of removed cells."""
        now = datetime.utcnow()
        removed = 0

        to_remove = []
        for cell_id, entry in self.cells.items():
            elapsed = (datetime.utcnow() - entry.last_heartbeat).total_seconds()
            if elapsed > self.heartbeat_timeout:
                entry.missed_heartbeats += 1

                if entry.missed_heartbeats >= self.max_missed_heartbeats:
                    if entry.status != "offline":
                        entry.status = "offline"
                        self._trigger_callback("cell_lost", entry.info.cell_id)
                    to_remove.append(entry.info.cell_id)
                elif elapsed > self.heartbeat_timeout / 2 and entry.status == "healthy":
                    entry.status = "degraded"
                    self._trigger_callback("cell_degraded", entry.info.cell_id)

        for cell_id in to_remove:
            self.unregister_cell(cell_id)
            removed += 1

        self._last_cleanup = time.time()
        return removed

    def register_callback(self, event: str, callback: callable):
        """Register a callback for registry events."""
        if event in self._callbacks:
            self._callbacks[event].append(callback)

    def _trigger_callback(self, event: str, cell_id: str):
        for callback in self._callbacks.get(event, []):
            try:
                callback(cell_id)
            except Exception:
                pass  # Ignore callback errors

    def get_stats(self) -> dict:
        healthy = sum(1 for e in self.cells.values() if e.status == "healthy")
        degraded = sum(1 for e in self.cells.values() if e.status == "degraded")
        offline = sum(1 for e in self.cells.values() if e.status == "offline")

        return {
            "total_cells": len(self.cells),
            "healthy": healthy,
            "degraded": degraded,
            "offline": offline,
            "capabilities": {cap: len(cells) for cap, cells in self.capability_index.items()},
            "regions": {reg: len(cells) for reg, cells in self.region_index.items()},
        }


# Async version for use with async orchestrators
class AsyncCellRegistry:
    """Async wrapper for CellRegistry with periodic cleanup."""

    def __init__(self, *args, **kwargs):
        self.registry = CellRegistry(*args, **kwargs)
        self._cleanup_task = None
        self._running = False

    async def start(self):
        """Start background cleanup task."""
        self._running = True
        import asyncio
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def stop(self):
        self._running = False
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

    async def _cleanup_loop(self):
        while self._running:
            await asyncio.sleep(30)  # Run cleanup every 30 seconds
            self.registry.cleanup()

    # Delegate methods to sync registry
    def register_cell(self, cell_info):
        return self.registry.register_cell(cell_info)

    def unregister_cell(self, cell_id):
        return self.registry.unregister_cell(cell_id)

    def heartbeat(self, cell_id, metadata=None):
        return self.registry.heartbeat(cell_id, metadata)

    def get_cell(self, cell_id):
        return self.registry.get_cell(cell_id)

    def get_healthy_cells(self, capability=None):
        return self.registry.get_healthy_cells(capability)

    def get_cells_by_capability(self, capability, healthy_only=True):
        return self.registry.get_cells_by_capability(capability, healthy_only)

    def get_cells_by_region(self, region_id, healthy_only=True):
        return self.registry.get_cells_by_region(region_id, healthy_only)

    def select_best_cell(self, capability, region_id=None):
        return self.registry.select_best_cell(capability, region_id)

    def get_stats(self):
        return self.registry.get_stats()

    def register_callback(self, event, callback):
        return self.registry.register_callback(event, callback)