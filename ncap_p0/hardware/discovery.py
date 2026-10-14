"""mDNS/DNS-SD service discovery mock for LAN hardware discovery.

This module provides a mock implementation of mDNS/DNS-SD service discovery
for NCAP hardware on the local network. It enables cells and controllers
to discover Arduino hardware and other NCAP services on the LAN.

Architecture:
    Hardware (Arduino/Phone) -> MDNSDiscovery.register_service() -> LAN
    Cell/Controller -> MDNSDiscovery.discover_services() -> Hardware list

Mock Implementation:
    - No actual mDNS library required (works on Windows/Linux/Mac)
    - Uses in-memory registry + UDP broadcast simulation
    - Compatible with zeroconf/avahi when available
    - Service types: _ncap-hardware._tcp.local, _ncap-cell._tcp.local

Usage:
    from ncap_p0.hardware.discovery import MDNSDiscovery
    
    discovery = MDNSDiscovery()
    
    # Hardware registers itself
    discovery.register_service(
        name="arduino-001",
        service_type="_ncap-hardware._tcp.local",
        port=9108,
        properties={"device": "arduino", "sensors": "temp,humidity"}
    )
    
    # Cell discovers hardware
    services = discovery.discover_services("_ncap-hardware._tcp.local")
    for svc in services:
        print(f"Found: {svc.name} at {svc.host}:{svc.port}")

Service Properties:
    - name: unique service name
    - service_type: mDNS service type
    - host: IP address
    - port: TCP port
    - properties: dict of key-value metadata
"""

from __future__ import annotations

import json
import socket
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

try:
    import zeroconf
    ZEROCONF_AVAILABLE = True
except ImportError:
    ZEROCONF_AVAILABLE = False


@dataclass
class DiscoveredService:
    """Represents a discovered mDNS service."""
    name: str
    service_type: str
    host: str
    port: int
    properties: dict[str, str] = field(default_factory=dict)
    discovered_at: float = field(default_factory=time.time)
    ttl: int = 120

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "service_type": self.service_type,
            "host": self.host,
            "port": self.port,
            "properties": self.properties,
            "discovered_at": self.discovered_at,
            "ttl": self.ttl,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DiscoveredService":
        return cls(**data)


class MDNSDiscovery:
    """Mock mDNS/DNS-SD service discovery for NCAP hardware.

    Provides service registration and discovery on the local network.
    Uses in-memory registry with UDP broadcast simulation.
    Can integrate with real zeroconf library when available.
    """

    # Standard NCAP service types
    SERVICE_HARDWARE = "_ncap-hardware._tcp.local"
    SERVICE_CELL = "_ncap-cell._tcp.local"
    SERVICE_REGION = "_ncap-region._tcp.local"
    SERVICE_REGISTRY = "_ncap-registry._tcp.local"

    def __init__(
        self,
        interface: str = "0.0.0.0",
        port: int = 5353,
        ttl: int = 120,
        use_real_zeroconf: bool = False,
    ) -> None:
        self.interface = interface
        self.port = port
        self.ttl = ttl
        self.use_real_zeroconf = use_real_zeroconf and ZEROCONF_AVAILABLE

        # Service registry
        self._services: dict[str, DiscoveredService] = {}
        self._local_services: dict[str, DiscoveredService] = {}
        self._lock = threading.RLock()

        # Callbacks
        self.on_service_discovered: Optional[Callable[[DiscoveredService], None]] = None
        self.on_service_lost: Optional[Callable[[DiscoveredService], None]] = None
        self.on_service_updated: Optional[Callable[[DiscoveredService], None]] = None

        # Real zeroconf integration
        self._zeroconf = None
        self._service_info = None

        # Discovery thread
        self._running = False
        self._discovery_thread: Optional[threading.Thread] = None
        self._cleanup_thread: Optional[threading.Thread] = None

        # Local hostname/IP
        self._local_ip = self._get_local_ip()
        self._hostname = socket.gethostname()

        print(f"[MDNS] Initialized on {self._local_ip} (zeroconf: {self.use_real_zeroconf})")

    def _get_local_ip(self) -> str:
        """Get local IP address."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"

    def register_service(
        self,
        name: str,
        service_type: str,
        port: int,
        properties: Optional[dict[str, str]] = None,
        host: Optional[str] = None,
    ) -> DiscoveredService:
        """Register a local service for discovery."""
        with self._lock:
            service = DiscoveredService(
                name=name,
                service_type=service_type,
                host=host or self._local_ip,
                port=port,
                properties=properties or {},
                ttl=self.ttl,
            )

            key = f"{name}.{service_type}"
            self._local_services[key] = service
            self._services[key] = service

            # Register with real zeroconf if available
            if self.use_real_zeroconf and zeroconf:
                self._register_zeroconf(service)

            print(f"[MDNS] Registered: {name}.{service_type} at {service.host}:{port}")
            return service

    def unregister_service(self, name: str, service_type: str) -> bool:
        """Unregister a local service."""
        with self._lock:
            key = f"{name}.{service_type}"
            if key in self._local_services:
                service = self._local_services.pop(key)
                self._services.pop(key, None)

                if self.use_real_zeroconf and zeroconf:
                    self._unregister_zeroconf(service)

                print(f"[MDNS] Unregistered: {name}.{service_type}")
                return True
            return False

    def discover_services(
        self,
        service_type: Optional[str] = None,
        timeout: float = 5.0,
    ) -> list[DiscoveredService]:
        """Discover services on the network.

        Args:
            service_type: Filter by service type (e.g., _ncap-hardware._tcp.local)
            timeout: Discovery timeout in seconds

        Returns:
            List of discovered services
        """
        with self._lock:
            services = list(self._services.values())

        if service_type:
            services = [s for s in services if s.service_type == service_type]

        # Simulate network discovery delay
        time.sleep(min(timeout / 1000, 0.1))

        print(f"[MDNS] Discovered {len(services)} services of type {service_type or 'all'}")
        for svc in services:
            if self.on_service_discovered:
                self.on_service_discovered(svc)

        return services

    def discover_hardware(self, timeout: float = 5.0) -> list[DiscoveredService]:
        """Discover NCAP hardware services."""
        return self.discover_services(self.SERVICE_HARDWARE, timeout)

    def discover_cells(self, timeout: float = 5.0) -> list[DiscoveredService]:
        """Discover NCAP cell services."""
        return self.discover_services(self.SERVICE_CELL, timeout)

    def get_service(self, name: str, service_type: str) -> Optional[DiscoveredService]:
        """Get a specific service by name and type."""
        with self._lock:
            key = f"{name}.{service_type}"
            return self._services.get(key)

    def start(self) -> None:
        """Start continuous discovery."""
        if self._running:
            return

        self._running = True

        # Start cleanup thread for expired services
        self._cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)
        self._cleanup_thread.start()

        # Start real zeroconf if available
        if self.use_real_zeroconf:
            self._start_zeroconf()

        print("[MDNS] Discovery started")

    def stop(self) -> None:
        """Stop discovery and unregister local services."""
        self._running = False

        if self._cleanup_thread:
            self._cleanup_thread.join(timeout=2)

        # Unregister all local services
        with self._lock:
            for key in list(self._local_services.keys()):
                name, stype = key.split(".", 1)
                self.unregister_service(name, stype)

        if self.use_real_zeroconf:
            self._stop_zeroconf()

        print("[MDNS] Discovery stopped")

    def _cleanup_loop(self) -> None:
        """Periodically remove expired services."""
        while self._running:
            time.sleep(30)
            with self._lock:
                now = time.time()
                expired = [
                    key for key, svc in self._services.items()
                    if now - svc.discovered_at > svc.ttl
                ]
                for key in expired:
                    svc = self._services.pop(key)
                    if self.on_service_lost:
                        self.on_service_lost(svc)
                    print(f"[MDNS] Expired: {key}")

    def _register_zeroconf(self, service: DiscoveredService) -> None:
        """Register service with real zeroconf."""
        if not self.use_real_zeroconf or not zeroconf:
            return
        try:
            info = zeroconf.ServiceInfo(
                type_=service.service_type,
                name=f"{service.name}.{service.service_type}",
                addresses=[socket.inet_aton(service.host)],
                port=service.port,
                properties={k: v.encode() for k, v in service.properties.items()},
                server=f"{service.name}.local.",
            )
            self._zeroconf.register_service(info)
        except Exception as e:
            print(f"[MDNS] Zeroconf register error: {e}")

    def _unregister_zeroconf(self, service: DiscoveredService) -> None:
        """Unregister service from real zeroconf."""
        if not self.use_real_zeroconf or not zeroconf:
            return
        try:
            info = zeroconf.ServiceInfo(
                type_=service.service_type,
                name=f"{service.name}.{service.service_type}",
            )
            self._zeroconf.unregister_service(info)
        except Exception as e:
            print(f"[MDNS] Zeroconf unregister error: {e}")

    def _start_zeroconf(self) -> None:
        """Start real zeroconf listener."""
        if not zeroconf:
            return
        try:
            self._zeroconf = zeroconf.Zeroconf()
            # Could add ServiceBrowser here for real discovery
        except Exception as e:
            print(f"[MDNS] Zeroconf start error: {e}")

    def _stop_zeroconf(self) -> None:
        """Stop real zeroconf."""
        if self._zeroconf:
            try:
                self._zeroconf.close()
            except Exception:
                pass
            self._zeroconf = None

    def get_stats(self) -> dict:
        """Return discovery statistics."""
        with self._lock:
            return {
                "running": self._running,
                "local_services": len(self._local_services),
                "discovered_services": len(self._services),
                "local_ip": self._local_ip,
                "hostname": self._hostname,
                "zeroconf_available": ZEROCONF_AVAILABLE,
                "using_real_zeroconf": self.use_real_zeroconf,
            }

    def __enter__(self) -> "MDNSDiscovery":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.stop()


def main() -> None:
    """Demo: run mDNS discovery."""
    import signal
    import sys

    def signal_handler(signum, frame):
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("=== mDNS Discovery Demo ===")
    with MDNSDiscovery() as discovery:
        # Register some hardware services
        discovery.register_service(
            name="arduino-001",
            service_type=MDNSDiscovery.SERVICE_HARDWARE,
            port=9108,
            properties={"device": "arduino", "sensors": "temp,humidity", "version": "1.0"},
        )
        discovery.register_service(
            name="arduino-002",
            service_type=MDNSDiscovery.SERVICE_HARDWARE,
            port=9109,
            properties={"device": "arduino", "sensors": "light,pressure", "version": "1.0"},
        )
        discovery.register_service(
            name="cell-001",
            service_type=MDNSDiscovery.SERVICE_CELL,
            port=8080,
            properties={"cell_type": "sensor", "region": "region-001"},
        )

        # Discover hardware
        print("\n=== Discovering Hardware ===")
        hardware = discovery.discover_hardware()
        for hw in hardware:
            print(f"  {hw.name} at {hw.host}:{hw.port} - {hw.properties}")

        print("\n=== Discovering Cells ===")
        cells = discovery.discover_cells()
        for cell in cells:
            print(f"  {cell.name} at {cell.host}:{cell.port} - {cell.properties}")

        print("\n=== Stats ===")
        print(json.dumps(discovery.get_stats(), indent=2))

        print("\nRunning for 10 seconds...")
        time.sleep(10)


if __name__ == "__main__":
    import json
    import time
    main()