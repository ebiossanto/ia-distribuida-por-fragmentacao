from __future__ import annotations

import argparse
import json

from .runtime import Simulation


def run_demo(cells: int, seed: int, loss_rate: float, latency_ms: int) -> dict:
    if cells < 4:
        raise ValueError("demo requires at least 4 cells")
    sim = Simulation(seed=seed, latency_ms=latency_ms, loss_rate=loss_rate)
    client = sim.add_cell("cell-client", 16, 16, "task.submit", seed + 1)
    sim.add_cell("cell-a", 16, 16, "vector.normalize", seed + 2)
    sim.add_cell("cell-b", 16, 8, "vector.transform", seed + 3)
    sim.add_cell("cell-c", 8, 2, "anomaly.score", seed + 4)
    for index in range(4, cells):
        sim.add_cell(f"cell-spare-{index:02d}", 16, 8, "vector.transform", seed + index)
    for cell in sim.cells.values():
        cell.discover(sim.now)
    correlation_id = client.submit(
        "cell-a",
        [round((i - 8) / 8, 3) for i in range(16)],
        sim.now,
        route=["cell-b", "cell-c"],
    )
    sim.run_until_idle()
    return {
        "correlation_id": correlation_id,
        "result": client.results.get(correlation_id),
        "transport": {"sent": sim.transport.sent, "dropped": sim.transport.dropped},
        "cells": {
            cell_id: {"state": cell.state, "peers": len(cell.peers),
                      "metrics": dict(cell.metrics), "events": cell.events}
            for cell_id, cell in sim.cells.items()
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="NCAP P0 in-process neural-cell simulator")
    parser.add_argument("--cells", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--loss-rate", type=float, default=0.0)
    parser.add_argument("--latency-ms", type=int, default=5)
    args = parser.parse_args()
    print(json.dumps(run_demo(args.cells, args.seed, args.loss_rate, args.latency_ms),
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
