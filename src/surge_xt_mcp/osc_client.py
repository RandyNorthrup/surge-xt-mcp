"""OSC bridge to a running Surge XT instance.

Protocol facts (verified against Surge XT source, ``OpenSoundControl.cpp``):

- Surge XT listens for OSC input on UDP 53280 by default and sends replies
  to 127.0.0.1:53281. Enable both directions in Surge XT via
  Menu -> OSC Settings (turn on OSC In and OSC Out).
- Every synthesis parameter lives under ``/param/...`` and takes a single
  normalized float (0.0-1.0). Query any parameter by prefixing the address
  with ``/q`` (for example ``/q/param/filter_1/cutoff``); Surge XT replies
  with the value, a display string, and ``/doc/...`` documentation messages.
- ``/q/all_params`` and ``/q/all_mods`` dump the full live catalog.
- Notes use ``/mnote`` (MIDI note number, velocity) and ``/fnote``
  (frequency Hz, velocity), all as floats. ``/allnotesoff`` silences notes.
- Patches use ``/patch/load`` (absolute path without extension),
  ``/patch/load_user`` (path relative to the user patch folder),
  ``/patch/save``, ``/patch/save_user``, ``/patch/random``, ``/patch/incr``
  and ``/patch/decr``. Query ``/q/patch`` returns the current patch path.
- Modulation uses ``/mod/[a|b/]<source>[/index]`` with arguments
  (target OSC address string, depth float).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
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

    def first_float(self) -> float | None:
        for reply in self.replies:
            for arg in reply.args:
                if isinstance(arg, float):
                    return arg
                if isinstance(arg, int):
                    return float(arg)
        return None

    def first_string(self) -> str | None:
        for reply in self.replies:
            for arg in reply.args:
                if isinstance(arg, str) and arg:
                    return arg
        return None


class SurgeOscClient:
    """Thread-safe OSC client with a background reply listener."""

    def __init__(self, config: ServerConfig) -> None:
        self._config = config
        self._sender = SimpleUDPClient(config.osc_host, config.osc_send_port)
        self._inbox: list[OscReply] = []
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._server: ThreadingOSCUDPServer | None = None
        self._thread: threading.Thread | None = None
        self._listen_error: str | None = None
        self._start_listener()

    @property
    def listen_error(self) -> str | None:
        return self._listen_error

    def _start_listener(self) -> None:
        dispatcher = Dispatcher()
        dispatcher.set_default_handler(self._on_message)
        try:
            self._server = ThreadingOSCUDPServer(
                ("127.0.0.1", self._config.osc_recv_port), dispatcher
            )
        except OSError as exc:
            self._listen_error = (
                f"Could not bind OSC reply port {self._config.osc_recv_port}: {exc}. "
                "Queries will time out; sends still work. Free the port or set "
                "SURGE_OSC_RECV_PORT to match Surge XT OSC Out."
            )
            return
        self._thread = threading.Thread(
            target=self._server.serve_forever, name="surge-osc-recv", daemon=True
        )
        self._thread.start()

    def _on_message(self, address: str, *args: object) -> None:
        with self._lock:
            self._inbox.append(OscReply(address=address, args=tuple(args)))
        self._event.set()

    def close(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def send(self, address: str, *args: float | str | int) -> None:
        """Send a fire-and-forget OSC message. Numeric note args must be floats."""
        payload: list[float | str | int] = list(args)
        self._sender.send_message(address, payload if len(payload) != 1 else payload[0])

    def query(self, address: str, timeout: float | None = None) -> QueryResult:
        """Send ``/q<address>`` and collect Surge XT replies for a short window."""
        wait = self._config.osc_timeout if timeout is None else timeout
        query_address = address if address.startswith("/q/") else f"/q{address}"
        with self._lock:
            self._inbox.clear()
        self._event.clear()
        self.send(query_address)
        deadline = time.monotonic() + wait
        # Surge answers parameter queries with up to 4 messages (value, ext,
        # doc, ext-doc). Collect until the window closes or replies settle.
        settle_after = 0.35
        last_count = 0
        last_change = time.monotonic()
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            self._event.wait(timeout=min(0.1, max(0.0, remaining)))
            with self._lock:
                count = len(self._inbox)
            if count != last_count:
                last_count = count
                last_change = time.monotonic()
            if count > 0 and (time.monotonic() - last_change) > settle_after:
                break
        with self._lock:
            replies = list(self._inbox)
        return QueryResult(address=address, replies=replies)

    def ping(self) -> QueryResult:
        """Liveness probe: ask Surge XT for its current patch path."""
        return self.query("/patch", timeout=self._config.osc_timeout)
