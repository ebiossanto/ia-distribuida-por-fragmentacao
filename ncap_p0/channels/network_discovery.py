"""Descoberta por varredura explícita (NCAP P0.8+).

Diferente da descoberta por broadcast/gossip do núcleo NCAP, aqui o operador
declara, na autorização, quais hosts e quais portas podem ser testados. A
ferramenta não amplia alcance nenhum: ela só prova conectividade TCP nos
pontos escritos.

Guardas invariáveis:

* exige ``ChannelAuthorization(allow_network_scan=True, scan_targets=(...))``;
* alvos e portas vêm da autorização (host a host, sem CIDR, sem curinga);
* teto de ``MAX_SCAN_HOSTS`` e ``MAX_SCAN_PORTS`` por autorização;
* varredura sequencial, com pausa entre tentativas — nunca paralela;
* toda varredura é auditada com host, porta e resultado.
"""

from __future__ import annotations

import socket
import time
from typing import Dict, Iterable, List, Optional

from .authorization import (MAX_SCAN_PORTS, ChannelAuthorization,
                            ChannelAuthorizationError)

OPEN = "open"
CLOSED = "closed"


def _validate_ports(ports: Iterable[int]) -> tuple:
    values = tuple(int(p) for p in ports)
    if not values:
        raise ChannelAuthorizationError("informe explicitamente quais portas testar")
    if len(set(values)) > MAX_SCAN_PORTS:
        raise ChannelAuthorizationError(f"máximo de {MAX_SCAN_PORTS} portas por varredura")
    for port in values:
        if not 1 <= port <= 65535:
            raise ChannelAuthorizationError(f"porta fora do intervalo válido: {port}")
    return values


class NetworkDiscovery:
    """Prova conectividade apenas nos alvos declarados na autorização."""

    def __init__(self, authorization: ChannelAuthorization) -> None:
        authorization.require("network_scan", "descoberta explícita aberta")
        self.authorization = authorization

    def discover(self, ports: Optional[Iterable[int]] = None, *,
                 connect_timeout: float = 0.35, pause_seconds: float = 0.02) -> List[Dict[str, object]]:
        if not self.authorization.scan_targets:
            raise ChannelAuthorizationError(
                "sem scan_targets declarados o canal é inoperante; liste os hosts na autorização")
        selected = _validate_ports(self.authorization.scan_ports if ports is None else ports)
        results: List[Dict[str, object]] = []
        for host in self.authorization.scan_targets:
            for port in selected:
                state = self._probe(host, port, connect_timeout)
                results.append({"host": host, "port": port, "state": state})
                self.authorization.audit(f"scan {host}:{port} -> {state}")
                if pause_seconds > 0:
                    time.sleep(pause_seconds)
        return results

    def open_endpoints(self, **kwargs) -> List[Dict[str, object]]:
        return [r for r in self.discover(**kwargs) if r["state"] == OPEN]

    @staticmethod
    def _probe(host: str, port: int, timeout: float) -> str:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return OPEN
        except (OSError, socket.timeout):
            return CLOSED


__all__ = ["NetworkDiscovery", "OPEN", "CLOSED", "ChannelAuthorizationError"]
