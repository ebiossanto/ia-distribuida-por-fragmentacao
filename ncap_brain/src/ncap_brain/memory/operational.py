"""Operational (short-term) memory for the Central Brain.

Guarda as interações recentes de cada sessão de conversa e as devolve como
contexto para o planejador — é o que permite ao cérebro conduzir uma
conversa coerente sem depender de LLM com histórico longo.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Deque, Dict, List, Optional

DEFAULT_SESSION = "default"


@dataclass(frozen=True)
class MemoryEntry:
    """One recorded interaction within a session."""

    goal: str
    success: bool
    summary: str
    evidence_count: int
    timestamp: str


class OperationalMemory:
    """Bounded short-term memory of recent interactions, per session."""

    def __init__(self, max_entries_per_session: int = 20):
        if max_entries_per_session < 1:
            raise ValueError("max_entries_per_session must be >= 1")
        self.max_entries_per_session = max_entries_per_session
        self._sessions: Dict[str, Deque[MemoryEntry]] = defaultdict(
            lambda: deque(maxlen=self.max_entries_per_session)
        )

    def record(
        self,
        session_id: str,
        goal: str,
        success: bool,
        summary: str,
        evidence_count: int,
    ) -> MemoryEntry:
        """Record one interaction; returns the stored entry."""
        entry = MemoryEntry(
            goal=goal,
            success=bool(success),
            summary=summary[:200],
            evidence_count=int(evidence_count),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        self._sessions[session_id].append(entry)
        return entry

    def recent(self, session_id: str, last_n: int = 3) -> List[MemoryEntry]:
        """Last ``last_n`` entries of a session, oldest first."""
        if last_n < 1:
            raise ValueError("last_n must be >= 1")
        return list(self._sessions.get(session_id, ()))[-last_n:]

    def context_for(self, session_id: str, last_n: int = 3) -> str:
        """Format recent interactions as planner context ("" if empty)."""
        entries = self.recent(session_id, last_n)
        if not entries:
            return ""
        lines = ["Interações recentes nesta sessão:"]
        for e in entries:
            mark = "ok" if e.success else "falhou"
            lines.append(
                f'- "{e.goal}" -> {mark} ({e.evidence_count} evidências)'
            )
        return "\n".join(lines)

    def clear(self, session_id: Optional[str] = None) -> None:
        """Clear one session, or all sessions when ``session_id`` is None."""
        if session_id is None:
            self._sessions.clear()
        else:
            self._sessions.pop(session_id, None)

    def session_count(self) -> int:
        return len(self._sessions)
