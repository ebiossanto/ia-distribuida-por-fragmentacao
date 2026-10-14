from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LamportClock:
    replica_id: str
    value: int = 0

    def tick(self) -> int:
        self.value += 1
        return self.value

    def observe(self, remote_value: int) -> int:
        if remote_value < 0:
            raise ValueError("logical clock cannot be negative")
        self.value = max(self.value, remote_value) + 1
        return self.value

    def stamp(self) -> dict:
        return {"counter": self.value, "replica_id": self.replica_id}
