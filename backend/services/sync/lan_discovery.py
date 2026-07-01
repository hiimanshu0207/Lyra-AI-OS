"""
Lyra AI OS — LAN Device Discovery
Uses mDNS/Zeroconf to advertise and discover Lyra devices on the local network.
"""
from __future__ import annotations

import asyncio
import socket
from dataclasses import dataclass
from typing import Callable

from zeroconf import ServiceInfo, ServiceBrowser, Zeroconf
from zeroconf.asyncio import AsyncZeroconf

from config import get_settings
from core.logging import get_logger

logger = get_logger(__name__)

SERVICE_TYPE = "_lyra._tcp.local."


@dataclass
class LANPeer:
    """A discovered Lyra device on the local network."""
    device_id: str
    device_name: str
    host: str
    port: int
    platform: str = "unknown"

    @property
    def address(self) -> str:
        return f"http://{self.host}:{self.port}"


class LANDiscovery:
    """
    Advertises this device and discovers peers via mDNS/Zeroconf.
    Calls on_peer_found/on_peer_lost callbacks when peers appear or disappear.
    """

    def __init__(
        self,
        on_peer_found: Callable[[LANPeer], None] | None = None,
        on_peer_lost: Callable[[str], None] | None = None,
    ) -> None:
        self._settings = get_settings()
        self._on_peer_found = on_peer_found
        self._on_peer_lost = on_peer_lost
        self._zeroconf: AsyncZeroconf | None = None
        self._browser: ServiceBrowser | None = None
        self._service_info: ServiceInfo | None = None
        self._peers: dict[str, LANPeer] = {}
        self._running = False

    async def start(self) -> None:
        """Start advertising and browsing."""
        if not self._settings.lan_discovery_enabled:
            logger.info("lan_discovery_disabled")
            return

        # Store main event loop for use from zeroconf's background thread
        self._loop = asyncio.get_event_loop()

        self._zeroconf = AsyncZeroconf()
        await self._register_service()
        self._browser = ServiceBrowser(
            self._zeroconf.zeroconf,
            SERVICE_TYPE,
            handlers=[self._on_service_state_change],
        )
        self._running = True
        logger.info(
            "lan_discovery_started",
            device_id=self._settings.device_id,
            port=self._settings.lan_port,
        )

    async def stop(self) -> None:
        """Unregister and stop discovery."""
        if not self._zeroconf:
            return
        if self._service_info:
            await self._zeroconf.async_unregister_service(self._service_info)
        if self._browser:
            self._browser.cancel()
        await self._zeroconf.async_close()
        self._running = False
        logger.info("lan_discovery_stopped")

    async def _register_service(self) -> None:
        """Advertise this device as a Lyra service on the LAN."""
        from zeroconf._exceptions import NonUniqueNameException

        hostname = socket.gethostname()
        local_ip = self._get_local_ip()

        self._service_info = ServiceInfo(
            SERVICE_TYPE,
            name=f"{self._settings.device_name}.{SERVICE_TYPE}",
            addresses=[socket.inet_aton(local_ip)],
            port=self._settings.lan_port,
            properties={
                b"device_id": self._settings.device_id.encode(),
                b"device_name": self._settings.device_name.encode(),
                b"platform": b"windows",
                b"version": self._settings.app_version.encode(),
            },
        )
        try:
            await self._zeroconf.async_register_service(self._service_info)
        except NonUniqueNameException:
            # Another instance registered the same name (e.g. previous run still in TTL).
            # allow_name_change lets Zeroconf auto-suffix the name (e.g. "Lyra-2").
            logger.warning("lan_name_conflict_retrying_with_rename")
            await self._zeroconf.async_register_service(
                self._service_info, allow_name_change=True
            )
        logger.info("lan_service_registered", ip=local_ip, port=self._settings.lan_port)

    def _on_service_state_change(
        self, zeroconf: Zeroconf, service_type: str, name: str, state_change
    ) -> None:
        """Called by Zeroconf when a service is added or removed."""
        from zeroconf import ServiceStateChange

        if state_change is ServiceStateChange.Added:
            loop = getattr(self, "_loop", None)
            if loop and loop.is_running():
                loop.call_soon_threadsafe(
                    asyncio.ensure_future,
                    self._handle_peer_added(zeroconf, service_type, name),
                )
        elif state_change is ServiceStateChange.Removed:
            self._handle_peer_removed(name)

    async def _handle_peer_added(
        self, zeroconf: Zeroconf, service_type: str, name: str
    ) -> None:
        info = ServiceInfo(service_type, name)
        await asyncio.get_event_loop().run_in_executor(
            None, info.request, zeroconf, 3000
        )
        if not info.addresses:
            return

        props = info.decoded_properties
        device_id = props.get("device_id", "")

        # Skip ourselves
        if device_id == self._settings.device_id:
            return

        host = socket.inet_ntoa(info.addresses[0])
        peer = LANPeer(
            device_id=device_id,
            device_name=props.get("device_name", name),
            host=host,
            port=info.port,
            platform=props.get("platform", "unknown"),
        )
        self._peers[device_id] = peer
        logger.info("lan_peer_found", device_id=device_id, host=host, port=info.port)

        if self._on_peer_found:
            self._on_peer_found(peer)

    def _handle_peer_removed(self, name: str) -> None:
        # Find peer by name and remove
        to_remove = [
            did for did, peer in self._peers.items()
            if peer.device_name in name
        ]
        for did in to_remove:
            self._peers.pop(did, None)
            logger.info("lan_peer_lost", device_id=did)
            if self._on_peer_lost:
                self._on_peer_lost(did)

    def get_peers(self) -> list[LANPeer]:
        return list(self._peers.values())

    def get_peer(self, device_id: str) -> LANPeer | None:
        return self._peers.get(device_id)

    @staticmethod
    def _get_local_ip() -> str:
        """Determine local IP by connecting a UDP socket."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
            except Exception:
                return "127.0.0.1"
