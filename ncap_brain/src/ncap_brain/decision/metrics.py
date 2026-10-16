"""Observabilidade da camada Jev/Laya (Fase L5 do plano).

Contadores em memoria, thread-safe, sem persistencia: ajudam a ver, em
execucao, quanto o System-1 esta sendo consultado e com que resultado
(decisoes, abstencoes, reprovacoes por seguranca, revisoes humanas, erros e
latencia media). Regra do projeto: nada de persistencia implicita.
"""
from __future__ import annotations

import threading
from typing import Any, Dict, Optional


class JevMetrics:
    """Contadores de decisao do System-1 (um por cliente Jev)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.decisions = 0
        self.cache_hits = 0
        self.abstentions = 0
        self.unsafe = 0
        self.needs_human = 0
        self.errors = 0
        self.total_latency_ms = 0.0

    def record(self, pack: Optional[Any], elapsed_ms: float,
               cache_hit: bool = False, error: bool = False) -> None:
        with self._lock:
            self.decisions += 1
            self.total_latency_ms += float(elapsed_ms)
            if cache_hit:
                self.cache_hits += 1
            if error:
                self.errors += 1
            if pack is not None:
                if not pack.decided():
                    self.abstentions += 1
                if not pack.safe():
                    self.unsafe += 1
                if pack.needs_human():
                    self.needs_human += 1

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            decisions = self.decisions
            return {
                "decisions": decisions,
                "cache_hits": self.cache_hits,
                "abstentions": self.abstentions,
                "unsafe": self.unsafe,
                "needs_human": self.needs_human,
                "errors": self.errors,
                "avg_latency_ms": round(self.total_latency_ms / decisions, 2) if decisions else 0.0,
            }

    def reset(self) -> None:
        with self._lock:
            self.decisions = 0
            self.cache_hits = 0
            self.abstentions = 0
            self.unsafe = 0
            self.needs_human = 0
            self.errors = 0
            self.total_latency_ms = 0.0
