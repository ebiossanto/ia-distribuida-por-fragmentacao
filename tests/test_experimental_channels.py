"""Canais experimentais: esteganografia, ICMP e descoberta explícita.

Todos os testes de rede usam somente o loopback e portas declaradas; nenhum
teste varredura ou contata host que o autorizador não listou.
"""

import socket
import unittest
from datetime import datetime, timezone
from pathlib import Path
import logging
import tempfile

from ncap_p0.channels import (ChannelAuthorization, ChannelAuthorizationError,
                              normalize_target)
from ncap_p0.channels import icmp_channel, network_discovery, steganography
from ncap_p0.channels.png_lsb import UnsupportedImageError, read_png, write_png
from ncap_p0.protocol import make_message

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def setUpModule():
    # A auditoria continua gravada em ChannelAuthorization.audit_log; só evitamos
    # poluir a saída dos testes com os avisos do logger.
    logging.getLogger("ncap_p0.channels").setLevel(logging.CRITICAL)


def tearDownModule():
    logging.getLogger("ncap_p0.channels").setLevel(logging.NOTSET)


def envelope(message_type="HELLO", payload=None):
    return make_message(message_type, "cell-a", "cell-b", payload or {"hello": "lab"},
                        now=NOW)


def full_authorization(**overrides):
    params = dict(operator="Euzébio Soares",
                  purpose="laboratório: medir transporte alternativo entre máquinas da bancada")
    params.update(overrides)
    return ChannelAuthorization(**params)


class AuthorizationTests(unittest.TestCase):
    def test_authorization_requires_operator_and_purpose(self):
        with self.assertRaises(ChannelAuthorizationError):
            ChannelAuthorization(operator="", purpose="x")
        with self.assertRaises(ChannelAuthorizationError):
            ChannelAuthorization(operator="op", purpose="  ")

    def test_authorization_rejects_cidr_and_wildcards(self):
        for target in ("10.0.0.0/24", "192.168.1.*", "10.0.0.1,10.0.0.2"):
            with self.assertRaises(ChannelAuthorizationError):
                normalize_target(target)

    def test_authorization_rejects_broadcast_and_multicast(self):
        for target in ("255.255.255.255", "224.0.0.5"):
            with self.assertRaises(ChannelAuthorizationError):
                normalize_target(target)

    def test_authorization_limits_host_and_port_count(self):
        with self.assertRaises(ChannelAuthorizationError):
            full_authorization(scan_targets=tuple(f"10.0.0.{i}" for i in range(40)))
        with self.assertRaises(ChannelAuthorizationError):
            full_authorization(scan_ports=tuple(range(1, 20)))

    def test_blocked_channel_is_audited_before_refusing(self):
        auth = full_authorization()
        with self.assertRaises(ChannelAuthorizationError):
            icmp_channel.IcmpChannel(auth)
        self.assertTrue(any("icmp" in line and "BLOQUEADO" in line for line in auth.audit_log))


class SteganographyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.image = self.folder / "carrier.png"
        # 48x48 RGB = 864 bytes; úteis = 864 - 40 (cabeçalho) = 824 bytes.
        width, height = 48, 48
        write_png(self.image, width, height, 3,
                  bytearray((i * 7) % 256 for i in range(width * height * 3)))
        self.auth = full_authorization(allow_steganography=True)

    def test_embed_and_extract_roundtrip(self):
        message = envelope()
        result = steganography.embed(message, self.image, self.folder / "out.png", self.auth)
        self.assertGreater(result["payload_bytes"], 0)
        self.assertEqual(steganography.extract(self.folder / "out.png", self.auth), message)

    def test_requires_explicit_switch(self):
        blocked = full_authorization()
        with self.assertRaises(ChannelAuthorizationError):
            steganography.embed(envelope(), self.image, self.folder / "out.png", blocked)
        self.assertTrue(any("BLOQUEADO" in line for line in blocked.audit_log))

    def test_refuses_payload_that_is_not_ncap_envelope(self):
        for payload in ({"kind": "binary"}, "texto", b"bytes"):
            with self.assertRaises(ChannelAuthorizationError):
                steganography.embed(payload, self.image, self.folder / "out.png", self.auth)

    def test_refuses_when_image_lacks_capacity(self):
        tiny = self.folder / "tiny.png"
        write_png(tiny, 4, 4, 3, bytearray(48))
        with self.assertRaises(UnsupportedImageError):
            steganography.embed(envelope(), tiny, self.folder / "out.png", self.auth)

    def test_refuses_non_png_carrier(self):
        forged = self.folder / "forged.png"
        forged.write_bytes(b"GIF89a-not-a-png")
        with self.assertRaises(UnsupportedImageError):
            steganography.embed(envelope(), forged, self.folder / "out.png", self.auth)

    def test_extract_detects_tampering(self):
        output = self.folder / "out.png"
        steganography.embed(envelope(), self.image, output, self.auth)
        width, height, channels, pixels = read_png(output)
        offset = steganography.HEADER_BYTES * 8 + 3
        pixels[offset] ^= 1
        write_png(output, width, height, channels, pixels)
        with self.assertRaises(ChannelAuthorizationError):
            steganography.extract(output, self.auth)

    def test_extract_reports_absence_without_erroring_format(self):
        with self.assertRaises(ChannelAuthorizationError):
            steganography.extract(self.image, self.auth)


class IcmpChannelTests(unittest.TestCase):
    def setUp(self):
        self.auth = full_authorization(allow_icmp=True, icmp_peers=("127.0.0.1",))

    def test_requires_explicit_switch(self):
        with self.assertRaises(ChannelAuthorizationError):
            icmp_channel.IcmpChannel(full_authorization())

    def test_requires_declared_peers(self):
        empty = full_authorization(allow_icmp=True)
        with self.assertRaises(ChannelAuthorizationError):
            icmp_channel.IcmpChannel(empty)
        channel = icmp_channel.IcmpChannel(self.auth)
        with self.assertRaises(ChannelAuthorizationError):
            channel.send_envelope("10.9.9.9", envelope())

    def test_envelope_roundtrip(self):
        message = envelope("HEARTBEAT", {"beat": 1})
        self.assertEqual(icmp_channel.decode_envelope(icmp_channel.encode_envelope(message)),
                         message)

    def test_envelope_rejects_arbitrary_content(self):
        for payload in ({"kind": "shell", "cmd": "whoami"}, "texto", None):
            with self.assertRaises(ChannelAuthorizationError):
                icmp_channel.encode_envelope(payload)

    def test_envelope_size_is_capped(self):
        huge = envelope(payload={"blob": "x" * icmp_channel.MAX_ENVELOPE_BYTES})
        with self.assertRaises(ChannelAuthorizationError):
            icmp_channel.encode_envelope(huge)

    def test_ping_loopback_is_audited(self):
        channel = icmp_channel.IcmpChannel(self.auth)
        channel.ping("127.0.0.1", timeout_seconds=1.0)
        self.assertTrue(any("icmp ping -> 127.0.0.1" in line for line in self.auth.audit_log))


class NetworkDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(16)
        self.open_port = self.listener.getsockname()[1]
        self.addCleanup(self.listener.close)

    def test_requires_explicit_switch(self):
        with self.assertRaises(ChannelAuthorizationError):
            network_discovery.NetworkDiscovery(full_authorization())

    def test_requires_declared_targets(self):
        scanner = network_discovery.NetworkDiscovery(
            full_authorization(allow_network_scan=True))
        with self.assertRaises(ChannelAuthorizationError):
            scanner.discover(ports=(self.open_port,))

    def test_discovers_only_declared_endpoints(self):
        auth = full_authorization(allow_network_scan=True,
                                  scan_targets=("127.0.0.1",),
                                  scan_ports=(self.open_port, 1))
        scanner = network_discovery.NetworkDiscovery(auth)
        results = scanner.discover(pause_seconds=0)
        self.assertEqual({r["host"] for r in results}, {"127.0.0.1"})
        by_port = {r["port"]: r["state"] for r in results}
        self.assertEqual(by_port[self.open_port], network_discovery.OPEN)
        self.assertEqual(by_port[1], network_discovery.CLOSED)
        self.assertEqual(scanner.open_endpoints(pause_seconds=0),
                         [{"host": "127.0.0.1", "port": self.open_port, "state": "open"}])
        self.assertTrue(any(f"127.0.0.1:{self.open_port} -> open" in line
                            for line in auth.audit_log))

    def test_invalid_port_is_refused(self):
        auth = full_authorization(allow_network_scan=True, scan_targets=("127.0.0.1",))
        scanner = network_discovery.NetworkDiscovery(auth)
        with self.assertRaises(ChannelAuthorizationError):
            scanner.discover(ports=(0,))
        with self.assertRaises(ChannelAuthorizationError):
            scanner.discover(ports=tuple(range(80, 100)))


if __name__ == "__main__":
    unittest.main()
