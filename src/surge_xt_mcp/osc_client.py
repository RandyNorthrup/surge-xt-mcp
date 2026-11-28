"""OSC bridge to a running Surge XT instance.

Queries share a single reply port. Only the active query collects matching messages.
"""

from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass, field

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

from surge_xt_mcp.config import ServerConfig


@dataclass
class OscReply:
    """One OSC message received from Surge XT."""

    address: str
    args: tuple[object, ...] = ()


@dataclass
class QueryResult:
    """Collected replies for a single OSC query."""

    address: str
    replies: list[OscReply] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.replies) > 0 and not any(r.address == "/error" for r in self.replies)

    @property
    def error_text(self) -> str | None:
        for reply in self.replies:
            if reply.address == "/error" and reply.args:
                return str(reply.args[0])
        return None

    def values(self) -> tuple[object, ...]:
        if self.ok:
            for reply in self.replies:
                if reply.address == self.address:
                    return reply.args
        return ()

    def first_float(self) -> float | None:
        for arg in self.values():
            if isinstance(arg, (int, float)):
                return float(arg)
        return None

    def first_string(self) -> str | None:
        return next((arg for arg in self.values() if isinstance(arg, str) and arg), None)


_BULK_LIMIT = 8192
_RECEIVE_BUFFER_BYTES = 4 * 1024 * 1024
_QUIET_SECONDS = 0.075
_BULK_QUIET_SECONDS = 0.25


def _matches(target: str, address: str) -> bool:
    if address in (target, "/error"):
        return True
    if target == "/all_params":
        return address.startswith(("/param/", "/doc/param/"))
    if target == "/all_mods":
        return address.startswith("/mod/")
    if target.startswith("/param/"):
        return address in (f"/doc{target}", f"/doc{target}/ext") or (
            address.startswith(target + "/") and address.endswith("+")
        )
    return False


class SurgeOscClient:
    """Thread-safe OSC client with a background reply listener."""

    def __init__(self, config: ServerConfig) -> None:
        self._config = config
        self._peer = socket.gethostbyname(config.osc_host)
        self._sender = SimpleUDPClient(self._peer, config.osc_send_port)
        self._condition = threading.Condition()
        self._query_lock = threading.Lock()
        self._active: QueryResult | None = None
        self._last_reply = 0.0
        self._server: BlockingOSCUDPServer | None = None
        self._thread: threading.Thread | None = None
        self._listen_error: str | None = None
        dispatcher = Dispatcher(strict_timing=False)
        dispatcher.set_default_handler(self._on_message, needs_reply_address=True)
        try:
            self._server = BlockingOSCUDPServer(
                (config.osc_listen_host, config.osc_recv_port), dispatcher
            )
            self._server.socket.setsockopt(
                socket.SOL_SOCKET, socket.SO_RCVBUF, _RECEIVE_BUFFER_BYTES
            )
        except OSError as exc:
            if self._server is not None:
                self._server.server_close()
                self._server = None
            self._listen_error = (
                f"Could not bind OSC reply port {config.osc_recv_port}: {exc}. "
                "Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT."
            )
            return
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.05},
            name="surge-osc-recv",
            daemon=True,
        )
        self._thread.start()

    @property
    def listen_error(self) -> str | None:
        return self._listen_error

    def _on_message(self, peer: tuple[str, int], address: str, *args: object) -> None:
        if peer[0] != self._peer:
            return
        with self._condition:
            active = self._active
            if active is None or not _matches(active.address, address):
                return
            if len(active.replies) == _BULK_LIMIT:
                active.replies.append(
                    OscReply("/error", ("OSC reply limit exceeded. Retry the query.",))
                )
            elif len(active.replies) < _BULK_LIMIT:
                active.replies.append(OscReply(address, args))
            self._last_reply = time.monotonic()
            self._condition.notify()

    def close(self) -> None:
        with self._query_lock:
            if self._server is not None:
                self._server.shutdown()
                self._server.server_close()
                self._server = None
            self._sender.close()
            self._listen_error = "OSC client closed."

    def send(self, address: str, *args: float | str | int) -> None:
        """Send one OSC datagram. A successful send does not acknowledge delivery."""
        self._sender.send_message(address, list(args))

    def query(
        self, address: str, timeout: float | None = None, *, args: tuple[str | float, ...] = ()
    ) -> QueryResult:
        """Serialize requests and collect only matching replies until quiet or deadline."""
        target = address.removeprefix("/q") if address.startswith("/q/") else address
        result = QueryResult(target)
        quiet = _BULK_QUIET_SECONDS if target in ("/all_params", "/all_mods") else _QUIET_SECONDS
        budget = self._config.osc_timeout if timeout is None else timeout
        deadline = time.monotonic() + budget
        if budget <= 0 or not self._query_lock.acquire(timeout=budget):
            result.replies.append(
                OscReply("/error", ("Timed out waiting for the OSC reply port.",))
            )
            return result
        try:
            with self._condition:
                if time.monotonic() >= deadline:
                    result.replies.append(
                        OscReply("/error", ("OSC query deadline expired before send.",))
                    )
                    return result
                if self.listen_error:
                    result.replies.append(OscReply("/error", (self.listen_error,)))
                    return result
                self._active = result
                try:
                    self.send(f"/q{target}", *args)
                    while True:
                        end = (
                            min(deadline, self._last_reply + quiet) if result.replies else deadline
                        )
                        remaining = end - time.monotonic()
                        if remaining <= 0 or len(result.replies) > _BULK_LIMIT:
                            break
                        self._condition.wait(remaining)
                finally:
                    self._active = None
        finally:
            self._query_lock.release()
        return result

    def ping(self) -> QueryResult:
        return self.query("/patch")
