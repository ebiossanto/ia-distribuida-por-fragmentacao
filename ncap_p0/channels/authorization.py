"""Autorização explícita para os canais experimentais (NCAP P0.8+).

Histórico da decisão
--------------------
No P0.7 esteganografia, ICMP como canal e varredura de rede foram classificados
como fora de escopo. A decisão foi **revisada pelo autor do trabalho**: os três
recursos voltam ao repositório, porém atrás de autorização explícita. As
regras abaixo são invariantes, não configurações temporárias:

1. Nada funciona sem ``ChannelAuthorization`` nomeado (operador + propósito).
2. Cada canal tem seu próprio interruptor (``allow_steganography``,
   ``allow_icmp``, ``allow_network_scan``). Ativar um não ativa os outros.
3. O alcance é uma lista de hosts/peers escritos **um a um**: sem CIDR, sem
   curinga, sem descoberta automática da rede.
4. Toda operação passa por ``ChannelAuthorization.audit`` — inclusive as
   bloqueadas. Não existe modo silencioso.
5. O que trafega por esses canais é envelope NCAP, nunca conteúdo arbitrário.

Isso mantém o núcleo NCAP (``ncap_p0.protocol`` e ``ncap_p0.organization``)
intocado: os canais são ferramentas de laboratório, não parte do protocolo.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
import logging
import re
from typing import List, Tuple

LOGGER = logging.getLogger("ncap_p0.channels")

MAX_SCAN_HOSTS = 32
MAX_SCAN_PORTS = 16
MAX_ICMP_PEERS = 16

_HOSTNAME = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,252}[A-Za-z0-9])?")
_WILDCARD_CHARS = frozenset("/*?,;[]")


class ChannelAuthorizationError(RuntimeError):
    """Um canal experimental foi usado sem autorização explícita válida."""


def normalize_target(value: str) -> str:
    """Normaliza um host e recusa curingas, CIDR e endereços coletivos."""
    text = str(value).strip()
    if not text:
        raise ChannelAuthorizationError("host vazio na lista explícita")
    if _WILDCARD_CHARS.intersection(text):
        raise ChannelAuthorizationError(
            f"alcance com curinga/CIDR não é permitido ({text!r}); declare host a host")
    if text.lower() == "localhost":
        return "127.0.0.1"
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        if not _HOSTNAME.fullmatch(text):
            raise ChannelAuthorizationError(f"host inválido: {text!r}")
        return text
    if address.is_multicast or address.is_unspecified:
        raise ChannelAuthorizationError(f"endereço coletivo não é permitido: {text!r}")
    if address.is_loopback:
        return str(address)
    if address.version == 4 and text.endswith(".255"):
        raise ChannelAuthorizationError(f"broadcast não é permitido: {text!r}")
    return str(address)


@dataclass
class ChannelAuthorization:
    """Credencial explícita, nomeada e auditável para os canais experimentais."""

    operator: str
    purpose: str
    allow_steganography: bool = False
    allow_icmp: bool = False
    allow_network_scan: bool = False
    icmp_peers: Tuple[str, ...] = ()
    scan_targets: Tuple[str, ...] = ()
    scan_ports: Tuple[int, ...] = ()
    audit_log: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.operator = str(self.operator).strip()
        self.purpose = str(self.purpose).strip()
        if not self.operator:
            raise ChannelAuthorizationError("a autorização exige o nome do operador")
        if not self.purpose:
            raise ChannelAuthorizationError("a autorização exige o propósito declarado")
        self.icmp_peers = tuple(normalize_target(p) for p in self.icmp_peers)
        if len(self.icmp_peers) > MAX_ICMP_PEERS:
            raise ChannelAuthorizationError(f"máximo de {MAX_ICMP_PEERS} peers ICMP")
        self.scan_targets = tuple(normalize_target(t) for t in self.scan_targets)
        if len(self.scan_targets) > MAX_SCAN_HOSTS:
            raise ChannelAuthorizationError(f"máximo de {MAX_SCAN_HOSTS} hosts por autorização")
        ports = tuple(int(p) for p in self.scan_ports)
        for port in ports:
            if not 1 <= port <= 65535:
                raise ChannelAuthorizationError(f"porta fora do intervalo válido: {port}")
        if len(set(ports)) > MAX_SCAN_PORTS:
            raise ChannelAuthorizationError(f"máximo de {MAX_SCAN_PORTS} portas por autorização")
        self.scan_ports = ports

    # -- auditoria ------------------------------------------------------------

    def audit(self, event: str) -> None:
        """Registra a operação. Nada nos canais roda sem passar por aqui."""
        record = f"operator={self.operator} purpose={self.purpose!r} :: {event}"
        self.audit_log.append(record)
        LOGGER.warning(record)

    # -- portões por canal -----------------------------------------------------

    def require(self, feature: str, detail: str = "") -> None:
        flag = f"allow_{feature}"
        if not getattr(self, flag, False):
            self.audit(f"{feature} BLOQUEADO (interruptor {flag} desligado)")
            raise ChannelAuthorizationError(
                f"canal experimental '{feature}' não autorizado: construa ChannelAuthorization"
                f" com {flag}=True, alcance explícito e propósito declarado")
        self.audit(f"{feature}: {detail}" if detail else feature)

    def require_peer(self, peer: str) -> str:
        """Só fala com peers declarados nesta autorização."""
        target = normalize_target(peer)
        if target not in self.icmp_peers:
            self.audit(f"icmp: peer não declarado recusado ({target!r})")
            raise ChannelAuthorizationError(
                f"peer ICMP não declarado: {target!r}; adicione-o a icmp_peers")
        return target
