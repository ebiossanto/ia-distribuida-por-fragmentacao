"""Canal ICMP de laboratório (NCAP P0.8+).

Dois usos, ambos explícitos e auditados:

* ``ping`` — descoberta/heartbeat (eco ICMP comum, sem carga útil);
* ``send_envelope`` — leva um envelope NCAP na carga do eco ICMP entre dois
  hosts que o operador declarou.

Guardas invariáveis:

* exige ``ChannelAuthorization(allow_icmp=True, icmp_peers=(...))`` — sem
  lista de peers declarados, o canal é inoperante;
* só envia envelope NCAP, com teto de ``MAX_ENVELOPE_BYTES``: não é um canal
  de comandos arbitrários;
* envio de carga usa socket bruto, que exige privilégio de administrador no
  Windows e root em POSIX — barreira natural, não burlada por código;
* toda tentativa (inclusive recusas) vai para o log de auditoria.
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys

from ncap_p0.protocol import MESSAGE_TYPES

from .authorization import ChannelAuthorization, ChannelAuthorizationError

MAX_ENVELOPE_BYTES = 512
_ICMP_ECHO_REQUEST = 8


class IcmpPermissionError(ChannelAuthorizationError):
    pass


def encode_envelope(payload: dict) -> bytes:
    if not isinstance(payload, dict) or payload.get("message_type") not in MESSAGE_TYPES:
        raise ChannelAuthorizationError("canal ICMP transporta somente envelope NCAP")
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(blob) > MAX_ENVELOPE_BYTES:
        raise ChannelAuthorizationError(
            f"envelope ICMP excede {MAX_ENVELOPE_BYTES} bytes; use o transporte TCP")
    return blob


def decode_envelope(blob: bytes) -> dict:
    envelope = json.loads(blob.decode("utf-8"))
    if not isinstance(envelope, dict) or envelope.get("message_type") not in MESSAGE_TYPES:
        raise ChannelAuthorizationError("carga ICMP não é envelope NCAP")
    return envelope


def _checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\x00"
    total = 0
    for index in range(0, len(data), 2):
        total += (data[index] << 8) | data[index + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


class IcmpChannel:
    """Canal ICMP restrito aos peers declarados na autorização."""

    def __init__(self, authorization: ChannelAuthorization) -> None:
        authorization.require("icmp", "canal ICMP aberto")
        if not authorization.icmp_peers:
            authorization.audit("icmp: recusado (nenhum peer declarado)")
            raise ChannelAuthorizationError(
                "canal ICMP inoperante: declare os peers em "
                "ChannelAuthorization(icmp_peers=(...))")
        self.authorization = authorization

    def ping(self, peer: str, timeout_seconds: float = 2.0) -> bool:
        """Descoberta/heartbeat: um único eco, sem carga útil."""
        target = self.authorization.require_peer(peer)
        if sys.platform == "win32":
            command = ["ping", "-n", "1", "-w", str(int(timeout_seconds * 1000)), target]
        else:
            command = ["ping", "-c", "1", "-W", str(max(1, int(timeout_seconds))), target]
        try:
            result = subprocess.run(command, capture_output=True, timeout=timeout_seconds + 5)
        except subprocess.TimeoutExpired:
            self.authorization.audit(f"icmp ping -> {target}: tempo esgotado")
            return False
        self.authorization.audit(f"icmp ping -> {target}: rc={result.returncode}")
        return result.returncode == 0

    def send_envelope(self, peer: str, envelope: dict) -> int:
        """Envia um envelope NCAP no eco ICMP. Exige privilégio de admin/root."""
        target = self.authorization.require_peer(peer)
        blob = encode_envelope(envelope)
        packet = self._echo_request(blob)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP) as sock:
                sock.settimeout(5.0)
                sock.sendto(packet, (target, 0))
        except PermissionError as exc:
            self.authorization.audit(f"icmp envio -> {target}: sem privilégio (admin/root)")
            raise IcmpPermissionError(
                "envio ICMP com carga exige privilégio de administrador") from exc
        self.authorization.audit(f"icmp envelope enviado -> {target}: {len(blob)} bytes")
        return len(blob)

    @staticmethod
    def _echo_request(payload: bytes) -> bytes:
        header = _icmp_header(_ICMP_ECHO_REQUEST, 0, payload)
        return _icmp_header(_ICMP_ECHO_REQUEST, _checksum(header), payload)


def _icmp_header(echo_type: int, checksum: int, payload: bytes) -> bytes:
    """Monta cabeçalho ICMP (tipo, checksum, id, seq) + carga."""
    return bytes([echo_type, 0]) + checksum.to_bytes(2, "big") + (0x4E43).to_bytes(2, "big") \
        + (0x0001).to_bytes(2, "big") + payload


__all__ = ["MAX_ENVELOPE_BYTES", "IcmpChannel", "IcmpPermissionError",
           "encode_envelope", "decode_envelope"]
