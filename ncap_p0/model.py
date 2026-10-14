from __future__ import annotations

from dataclasses import dataclass
from math import tanh
import random
from typing import Iterable, List


@dataclass
class TinyMLP:
    """A deterministic 16-16-8 MLP implemented with the Python standard library."""

    input_size: int
    hidden_size: int
    output_size: int
    w1: List[List[float]]
    b1: List[float]
    w2: List[List[float]]
    b2: List[float]

    @classmethod
    def seeded(cls, seed: int, input_size: int = 16, hidden_size: int = 16,
               output_size: int = 8) -> "TinyMLP":
        rng = random.Random(seed)
        scale1 = (2.0 / max(1, input_size)) ** 0.5
        scale2 = (2.0 / max(1, hidden_size)) ** 0.5
        w1 = [[rng.uniform(-scale1, scale1) for _ in range(input_size)]
              for _ in range(hidden_size)]
        b1 = [0.0] * hidden_size
        w2 = [[rng.uniform(-scale2, scale2) for _ in range(hidden_size)]
              for _ in range(output_size)]
        b2 = [0.0] * output_size
        return cls(input_size, hidden_size, output_size, w1, b1, w2, b2)

    @staticmethod
    def _dense(weights: List[List[float]], bias: List[float],
               vector: List[float]) -> List[float]:
        return [sum(w * x for w, x in zip(row, vector)) + b
                for row, b in zip(weights, bias)]

    def infer(self, values: Iterable[float]) -> List[float]:
        vector = [float(v) for v in values]
        if len(vector) != self.input_size:
            raise ValueError(f"expected vector length {self.input_size}, got {len(vector)}")
        hidden = [max(0.0, v) for v in self._dense(self.w1, self.b1, vector)]
        return [tanh(v) for v in self._dense(self.w2, self.b2, hidden)]
