"""OSC bridge to a running Surge XT instance.

Queries share a single reply port. Only the active query collects matching messages.
"""

from __future__ import annotations

import errno
import math
import re
import socket
import threading
import time
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

from surge_xt_mcp.config import ServerConfig


def wire_integer(value: int) -> bool:
    """Surge casts OSC float32 to signed int32. Reject values rounded in transit."""
    return -(2**31) <= value < 2**31 and value % (1 << max(0, abs(value).bit_length() - 24)) == 0


LEGACY_PATCH_ERROR = "No query available for 'patch'"


def legacy_parameter(args: tuple[object, ...]) -> tuple[float, str, str] | None:
    """Decode the 1.3.0 dispatcher's string-only reply from an exact /param address."""
    if len(args) != 1 or not isinstance(args[0], str):
        return None
    display = args[0].strip()
    if display in ("yes", "no"):
        return float(display == "yes"), display, "bool"
    if re.fullmatch(r"[+-]?[0-9]{1,10}", display):
        value = int(display)
        if wire_integer(value):
            return float(value), display, "discrete"
    if display.endswith(" (normalized)"):
        name, sep, number = display.removesuffix(" (normalized)").rpartition(" ")
        if sep:
            try:
                normalized = float(number)
            except ValueError:
                return None
            if math.isfinite(normalized) and 0 <= normalized <= 1:
                return normalized, name, "float"
    return None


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
                    if self.address.startswith("/param/") and (
                        legacy := legacy_parameter(reply.args)
                    ):
                        return legacy[:2]
                    return reply.args
        return ()

    def first_float(self) -> float | None:
        for arg in self.values():
            if isinstance(arg, (int, float)):
                return float(arg)
        return None

    def first_string(self) -> str | None:
        return next((arg for arg in self.values() if isinstance(arg, str) and arg), None)


_EVENT_HISTORY = 512
_BULK_LIMIT = 8192
_RECEIVE_BUFFER_BYTES = 4 * 1024 * 1024
_QUIET_SECONDS = 0.075
_BULK_QUIET_SECONDS = 0.25
_REBIND_SECONDS = 2.0
_WINDOWS_ADDRESS_IN_USE = 10048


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
        self._stream_id = uuid.uuid4().hex
        self._sequence = 0
        self._observed: OrderedDict[str, tuple[object, ...]] = OrderedDict()
        self._events: deque[tuple[int, OscReply, str]] = deque(maxlen=_EVENT_HISTORY)
        self._last_reply = 0.0
        self._patch_revision = 0
        self._last_patch: str | None = None
        self._legacy_protocol: bool | None = None
        self._next_protocol_probe = 0.0
        self._server: BlockingOSCUDPServer | None = None
        self._thread: threading.Thread | None = None
        self._listen_error: str | None = None
        self._bind_lock = threading.Lock()
        self._next_bind = 0.0
        self._closed = False
        self._dispatcher = Dispatcher(strict_timing=False)
        self._dispatcher.set_default_handler(self._on_message, needs_reply_address=True)
        self._bind()

    def _bind(self) -> None:
        config = self._config
        listener: BlockingOSCUDPServer | None = None
        try:
            listener = BlockingOSCUDPServer(
                (config.osc_listen_host, config.osc_recv_port), self._dispatcher
            )
            listener.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, _RECEIVE_BUFFER_BYTES)
        except OSError as exc:
            if listener is not None:
                listener.server_close()
            in_use = (
                exc.errno == errno.EADDRINUSE
                or getattr(exc, "winerror", None) == _WINDOWS_ADDRESS_IN_USE
            )
            cause = (
                "Another program holds it, often a second surge-xt-mcp started by another MCP "
                "client. Close that client or share one server over Streamable HTTP "
                "(MCP_TRANSPORT=http). "
                if in_use
                else ""
            )
            self._listen_error = (
                f"Could not bind OSC reply port {config.osc_recv_port}: {exc}. {cause}"
                "Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. "
                "The bind is retried on later calls."
            )
            self._next_bind = time.monotonic() + _REBIND_SECONDS
            return
        self._server = listener
        self._listen_error = None
        self._thread = threading.Thread(
            target=listener.serve_forever,
            kwargs={"poll_interval": 0.05},
            name="surge-osc-recv",
            daemon=True,
        )
        self._thread.start()

    def _recover_listener(self) -> None:
        """Retry a failed bind so readback returns once the other process frees the port."""
        with self._bind_lock:
            if self._server is None and not self._closed and time.monotonic() >= self._next_bind:
                self._bind()

    @property
    def listen_error(self) -> str | None:
        return self._listen_error

    def _on_message(self, peer: tuple[str, int], address: str, *args: object) -> None:
        if peer[0] != self._peer:
            return
        with self._condition:
            if address == "/patch/load" and args and isinstance(args[0], str) and args[0]:
                self._patch_revision += 1
                self._last_patch = args[0]
                self._condition.notify_all()
            active = self._active
            if active is None or not _matches(active.address, address):
                if address in ("/patch", "/patch/load", "/error") or address.startswith(
                    ("/param/", "/mod/", "/wavetable/", "/tuning/")
                ):
                    self._sequence += 1
                    self._events.append((self._sequence, OscReply(address, args), "push"))
                    self._condition.notify_all()
                return
            if active.address == "/patch":
                if address == "/error" and args == (LEGACY_PATCH_ERROR,):
                    self._legacy_protocol = True
                elif address == "/patch":
                    self._legacy_protocol = False
            elif address.startswith("/param/") and args:
                if legacy_parameter(args) is not None:
                    self._legacy_protocol = True
                elif isinstance(args[0], (float, int)):
                    self._legacy_protocol = False
            if len(active.replies) == _BULK_LIMIT:
                active.replies.append(
                    OscReply("/error", ("OSC reply limit exceeded. Retry the query.",))
                )
            elif len(active.replies) < _BULK_LIMIT:
                active.replies.append(OscReply(address, args))
            self._last_reply = time.monotonic()
            self._condition.notify_all()

    def changes(
        self,
        cursor: str,
        prefix: str,
        limit: int,
        wait: float,
        cancelled: threading.Event | None = None,
        watch_address: str = "",
    ) -> dict[str, object]:
        """Optionally sample one exact control on hosts which suppress unsolicited OSC Out."""
        if not watch_address:
            return self._event_page(cursor, prefix, limit, wait, cancelled)
        valid_address = (
            watch_address in ("/patch", "/tuning/scl", "/tuning/kbm")
            or re.fullmatch(r"/param/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+", watch_address)
            or re.fullmatch(r"/wavetable/[ab]/osc/[1-3]/id", watch_address)
        )
        if not valid_address or not watch_address.startswith(prefix) or not 0 <= wait <= 30:
            return {
                "ok": False,
                "error": (
                    "Choose a patch, base parameter, tuning or wavetable ID matching the prefix. "
                    "Use wait_seconds 0-30."
                ),
            }
        deadline = time.monotonic() + wait
        page = self._event_page(cursor, prefix, limit, 0, cancelled)
        if not page["ok"] or page["count"]:
            return page
        while True:
            # A zero wait requests one snapshot; positive waits share one deadline.
            budget = min(self._config.osc_timeout, 0.5)
            if wait:
                budget = min(budget, deadline - time.monotonic())
                if budget <= 0:
                    return page
            sample = self.query(watch_address, timeout=budget)
            if not sample.values():
                return {
                    "ok": False,
                    "error": sample.error_text
                    or f"No readback at {watch_address}. Check surge_status.",
                }
            remaining = max(0.0, deadline - time.monotonic())
            page = self._event_page(cursor, prefix, limit, min(remaining, 0.25), cancelled)
            if not page["ok"] or page["count"] or time.monotonic() >= deadline:
                return page

    def _record_snapshot(self, result: QueryResult) -> None:
        if not (
            result.address == "/patch"
            or result.address.startswith(("/param/", "/wavetable/", "/tuning/"))
        ):
            return
        values = result.values()
        if not values:
            return
        previous = self._observed.pop(result.address, None)
        self._observed[result.address] = values
        if len(self._observed) > _EVENT_HISTORY:
            self._observed.popitem(last=False)
        if previous is not None and previous != values:
            self._sequence += 1
            self._events.append((self._sequence, OscReply(result.address, values), "readback"))
            self._condition.notify_all()

    def _event_page(
        self,
        cursor: str,
        prefix: str,
        limit: int,
        wait: float,
        cancelled: threading.Event | None = None,
    ) -> dict[str, object]:
        """Read bounded unsolicited messages using a cursor specific to this listener instance."""
        if (
            not 1 <= limit <= _EVENT_HISTORY
            or not 0 <= wait <= 30
            or (prefix and not prefix.startswith("/"))
        ):
            return {"ok": False, "error": "Use an OSC prefix, limit 1-512, and wait_seconds 0-30."}
        deadline = time.monotonic() + wait
        self._recover_listener()
        with self._condition:
            after = 0
            if cursor:
                stream, _, raw_position = cursor.partition(":")
                if (
                    stream != self._stream_id
                    or not raw_position.isascii()
                    or not raw_position.isdigit()
                    or len(raw_position) > 20
                ):
                    return {
                        "ok": False,
                        "error": "Invalid or expired cursor. Start with an empty cursor.",
                    }
                after = int(raw_position)
                if after > self._sequence:
                    return {
                        "ok": False,
                        "error": "Cursor is ahead of this listener. Start with an empty cursor.",
                    }
            while True:
                if self.listen_error:
                    return {"ok": False, "error": self.listen_error}
                if cancelled is not None and cancelled.is_set():
                    return {"ok": False, "error": "Event wait canceled."}
                rows = [
                    (n, r, source)
                    for n, r, source in self._events
                    if n > after and r.address.startswith(prefix)
                ]
                remaining = deadline - time.monotonic()
                if rows or remaining <= 0:
                    break
                self._condition.wait(min(remaining, 0.25) if cancelled is not None else remaining)
            page = rows[:limit]
            more = len(rows) > limit
            position = page[-1][0] if more else self._sequence
            oldest = self._events[0][0] if self._events else self._sequence + 1
            return {
                "ok": True,
                "events": [
                    {"sequence": n, "address": r.address, "args": r.args, "source": source}
                    for n, r, source in page
                ],
                "next_cursor": f"{self._stream_id}:{position}",
                "more": more,
                "missed": max(0, oldest - 1 - after),
                "count": len(page),
            }

    def uses_legacy_protocol(self) -> bool:
        """Probe briefly before version-specific sends when the peer protocol is unknown."""
        with self._condition:
            if self._legacy_protocol is not None:
                return self._legacy_protocol
            if time.monotonic() < self._next_protocol_probe:
                return False
            self._next_protocol_probe = time.monotonic() + 5.0
        self.query("/patch", timeout=min(self._config.osc_timeout, _BULK_QUIET_SECONDS))
        return self._legacy_protocol is True

    def patch_notification(self, after: int = -1, timeout: float = 0.0) -> tuple[int, str | None]:
        """Read or wait for a new legacy patch-loaded notification from the configured peer."""
        with self._condition:
            if self._patch_revision <= after:
                self._condition.wait_for(lambda: self._patch_revision > after, timeout)
            return self._patch_revision, self._last_patch

    def close(self) -> None:
        with self._query_lock, self._bind_lock:
            self._closed = True
            if self._server is not None:
                self._server.shutdown()
                self._server.server_close()
                self._server = None
            self._sender.close()
            with self._condition:
                self._listen_error = "OSC client closed."
                self._condition.notify_all()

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
            self._recover_listener()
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
                    self._record_snapshot(result)
                finally:
                    self._active = None
        finally:
            self._query_lock.release()
        return result

    def ping(self) -> QueryResult:
        return self.query("/patch")
