"""OSC bridge to a running Surge XT instance.

Queries share a single reply port. Only the active query collects matching messages.

Surge XT sends every reply to one UDP port, and only one process can bind it. The first server
to start owns the port. A server that finds it taken asks the owner for a copy of each datagram
from Surge XT, renews that request while it runs, and binds the port itself when the owner is
gone. Requests are honored for this machine only.
"""

from __future__ import annotations

import contextlib
import ctypes
import errno
import ipaddress
import math
import re
import socket
import sys
import threading
import time
import uuid
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_message_builder import build_msg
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
        """The latest answer for the address. Servers that share a reply port also hear the
        answers to each other's queries, and an older one may arrive first."""
        if self.ok:
            for reply in reversed(self.replies):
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
_OBSERVED_LIMIT = 4096  # last values seen, enough for every control of a patch
_BULK_LIMIT = 8192
_RECEIVE_BUFFER_BYTES = 4 * 1024 * 1024
_QUIET_SECONDS = 0.075
_BULK_QUIET_SECONDS = 0.25
_REBIND_SECONDS = 2.0
_WINDOWS_ADDRESS_IN_USE = 10048

# Messages between servers on one machine that share a reply port. Surge XT sends none of these.
_RELAY = "/surge-xt-mcp/relay"  # guest to owner: copy the replies to me. Sent again to renew.
_RELAY_OK = f"{_RELAY}/ok"  # owner to guest: you are on the list for this many seconds
_RELAY_REFUSED = f"{_RELAY}/refused"  # owner to guest, with the reason
_RELAY_BYE = f"{_RELAY}/bye"  # either side is closing
_RELAY_PREFIX = _RELAY.encode()
_RELAY_LEASE_SECONDS = 6.0
_RELAY_RENEW_SECONDS = 1.5
_RELAY_ANSWER_SECONDS = 0.25
_RELAY_RENEW_ATTEMPTS = 2
_RELAY_TAKEOVER_SECONDS = 1.0
_RELAY_GUESTS = 32
_STATE_PREFIXES = ("/param/", "/wavetable/", "/tuning/")
_SIO_UDP_CONNRESET = 0x9800000C


def _reachable(host: str) -> str | None:
    """The IPv4 address at which a process on this machine reaches a listener bound to host.

    None when host is neither an IPv4 address nor a name for one. Surge XT sends OSC over IPv4.
    """
    try:
        found = socket.getaddrinfo(host, None, family=socket.AF_INET, type=socket.SOCK_DGRAM)
        address = ipaddress.IPv4Address(str(found[0][4][0]))
    except (OSError, ValueError, IndexError):
        return None
    return "127.0.0.1" if address.is_unspecified else str(address)


def _ignore_port_unreachable(sock: socket.socket) -> None:
    """Keep Windows from failing a receive because an earlier send found a closed port.

    A reply listener also sends: copies to guests, or requests to an owner. Windows reports each
    such datagram that reached a closed port as a connection reset on the socket's next receive.
    """
    if sys.platform == "win32":
        off, returned = ctypes.c_ulong(0), ctypes.c_ulong(0)
        ctypes.windll.ws2_32.WSAIoctl(
            ctypes.c_size_t(sock.fileno()),
            _SIO_UDP_CONNRESET,
            ctypes.byref(off),
            ctypes.sizeof(off),
            None,
            0,
            ctypes.byref(returned),
            None,
            None,
        )


def _comparable(address: str, args: tuple[object, ...]) -> tuple[object, ...]:
    """The form in which values are compared. A 1.3.0 text reply is reduced as readback is."""
    if address.startswith("/param/") and (legacy := legacy_parameter(args)):
        return legacy[:2]
    return args


class _ReplyServer(BlockingOSCUDPServer):
    """Reply listener that shows each raw datagram to the client before it is decoded."""

    def __init__(
        self,
        address: tuple[str, int],
        dispatcher: Dispatcher,
        copy: Callable[[bytes, socket.socket, tuple[str, int]], None],
    ) -> None:
        self._copy = copy
        super().__init__(address, dispatcher, family=socket.AF_INET)

    def verify_request(self, request: Any, client_address: Any) -> bool:
        if not super().verify_request(request, client_address):
            return False
        data, listener = request
        self._copy(data, listener, (client_address[0], client_address[1]))
        return True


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
        self._server: _ReplyServer | None = None
        self._thread: threading.Thread | None = None
        self._listen_error: str | None = None
        self._bind_lock = threading.Lock()
        self._next_bind = 0.0
        self._closed = False
        self._local_ip = _reachable(config.osc_listen_host)
        # Owner side: servers that asked for copies, with the time each request runs out.
        self._guests: dict[tuple[str, int], float] = {}
        self._guests_lock = threading.Lock()
        # Guest side: the server that owns the reply port and passes Surge XT's replies on.
        self._owner: tuple[str, int] | None = None
        self._owner_left = False
        self._answered = threading.Event()
        self._refusal: str | None = None
        self._wake = threading.Event()
        # Set while replies reach this server: it owns the port, or its owner has confirmed
        # the request. Clear while the port changes hands, when a reply would be lost.
        self._ready = threading.Event()
        # Counts handovers, so a read can tell that its answer may have gone to a closed port.
        self._handovers = 0
        self._dispatcher = Dispatcher(strict_timing=False)
        self._dispatcher.set_default_handler(self._on_message, needs_reply_address=True)
        self._bind()

    def _listen(self, host: str, port: int) -> _ReplyServer:
        listener = _ReplyServer((host, port), self._dispatcher, self._copy_to_guests)
        try:
            listener.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, _RECEIVE_BUFFER_BYTES)
            _ignore_port_unreachable(listener.socket)
        except OSError:
            listener.server_close()
            raise
        return listener

    def _serve(self, listener: _ReplyServer) -> None:
        self._server = listener
        self._thread = threading.Thread(
            target=listener.serve_forever,
            kwargs={"poll_interval": 0.05},
            name="surge-osc-recv",
            daemon=True,
        )
        self._thread.start()

    def _retire(self, listener: _ReplyServer) -> None:
        """Stop a listener. Never call this on the listener's own thread."""
        listener.shutdown()
        listener.server_close()
        if self._server is listener:
            self._server = None

    def _bind(self) -> None:
        config = self._config
        self._ready.clear()
        self._owner = None
        self._owner_left = False
        self._refusal = None
        if self._local_ip is None:
            self._listen_error = (
                "SURGE_OSC_LISTEN_HOST must be an IPv4 address or a name for one, not "
                f"{config.osc_listen_host!r}. Surge XT sends OSC over IPv4."
            )
            self._next_bind = math.inf
            return
        try:
            listener = self._listen(config.osc_listen_host, config.osc_recv_port)
        except OSError as exc:
            in_use = (
                exc.errno == errno.EADDRINUSE
                or getattr(exc, "winerror", None) == _WINDOWS_ADDRESS_IN_USE
            )
            if in_use and self._join(self._local_ip):
                self._listen_error = None
                return
            if self._refusal:
                cause = f"The server that holds it does not share it: {self._refusal} "
            elif in_use:
                cause = (
                    "Another program holds it and did not answer a request to share it. If that "
                    "is a surge-xt-mcp older than 0.2.1, update and restart it: current servers "
                    "share the port. "
                )
            elif isinstance(exc, PermissionError):
                cause = (
                    "The system does not let this process use that port. On Windows, Hyper-V and "
                    "WSL reserve port ranges that can include it. Choose another pair of ports "
                    "in Surge XT's OSC settings and set SURGE_OSC_SEND_PORT and "
                    "SURGE_OSC_RECV_PORT to match. "
                )
            else:
                cause = ""
            self._listen_error = (
                f"Could not bind OSC reply port {config.osc_recv_port}: {exc}. {cause}"
                "Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. "
                "The bind is retried on later calls."
            )
            self._next_bind = time.monotonic() + _REBIND_SECONDS
            return
        self._serve(listener)
        self._listen_error = None
        self._ready.set()

    def _join(self, local_ip: str) -> bool:
        """Ask the server that owns the reply port to copy Surge XT's replies to this one."""
        try:
            listener = self._listen(local_ip, 0)
        except OSError:
            return False
        self._owner = (local_ip, self._config.osc_recv_port)
        self._serve(listener)
        if self._lease(listener, attempts=1):
            self._ready.set()
            threading.Thread(
                target=self._renew, args=(listener,), name="surge-osc-lease", daemon=True
            ).start()
            return True
        self._retire(listener)
        self._owner = None
        return False

    def _lease(self, listener: _ReplyServer, attempts: int) -> bool:
        """Request or renew this server's place on the owner's list. False without a yes."""
        owner = self._owner
        if owner is None:
            return False
        request = build_msg(_RELAY, (self._peer, self._config.osc_send_port)).dgram
        for _ in range(attempts):
            self._answered.clear()
            try:
                listener.socket.sendto(request, owner)
            except OSError:
                return False
            if self._answered.wait(_RELAY_ANSWER_SECONDS):
                return self._refusal is None and not self._owner_left
        return False

    def _renew(self, listener: _ReplyServer) -> None:
        """Guest side: stay on the owner's list, and bind the port when the owner is gone."""
        while self._server is listener:
            self._wake.wait(_RELAY_RENEW_SECONDS)
            self._wake.clear()
            if self._server is not listener:
                return
            if not self._owner_left and self._lease(listener, _RELAY_RENEW_ATTEMPTS):
                self._guest_state(listener, None)
            elif self._take_over(listener):
                return

    def _guest_state(self, listener: _ReplyServer, error: str | None) -> None:
        """Record whether this guest hears an owner, unless it was closed or replaced since."""
        with self._bind_lock:
            if self._server is listener and not self._closed:
                self._listen_error = error
                if error is None:
                    self._ready.set()

    def _take_over(self, listener: _ReplyServer) -> bool:
        """Bind the reply port its owner left. True once this server owns it, or is closed.

        While another process holds the port, this server keeps its own socket and asks again.
        The holder may be another guest that bound the port first, or the owner answering late.
        """
        config = self._config
        self._ready.clear()
        with self._condition:
            self._handovers += 1
            self._condition.notify_all()
        deadline = time.monotonic() + _RELAY_TAKEOVER_SECONDS
        owns = False
        while True:
            with self._bind_lock:
                if self._server is not listener or self._closed:
                    return True
                try:
                    replacement = self._listen(config.osc_listen_host, config.osc_recv_port)
                except OSError:
                    self._owner_left = False
                else:
                    self._retire(listener)
                    self._owner = None
                    self._owner_left = False
                    self._serve(replacement)
                    self._listen_error = None
                    self._ready.set()
                    owns = True
            if owns:
                break
            if self._lease(listener, attempts=1):
                self._guest_state(listener, None)
                break
            if time.monotonic() >= deadline:
                reason = (
                    f"the server there does not share it: {self._refusal}"
                    if self._refusal
                    else "whatever holds the port now does not answer."
                )
                self._guest_state(
                    listener,
                    f"The server that owned OSC reply port {config.osc_recv_port} is gone or "
                    f"silent, and {reason} Readback returns when a server answers there or "
                    "the port is free.",
                )
                break
            # A closing owner says goodbye a moment before its socket is released.
            time.sleep(0.05)
        with self._condition:
            self._condition.notify_all()
        return owns

    def _recover_listener(self) -> None:
        """Retry a failed bind so readback returns once the other process frees the port."""
        with self._bind_lock:
            if self._server is None and not self._closed and time.monotonic() >= self._next_bind:
                self._bind()

    @property
    def listen_error(self) -> str | None:
        return self._listen_error

    @property
    def reply_mode(self) -> str:
        """direct: this server owns the reply port. shared: its owner passes the replies on."""
        if self._server is None or self._listen_error or not self._ready.is_set():
            return "unavailable"
        return "direct" if self._owner is None else "shared"

    @property
    def reply_guests(self) -> int:
        """How many other servers currently receive copies of the replies from this one."""
        now = time.monotonic()
        with self._guests_lock:
            return sum(expires > now for expires in self._guests.values())

    def _is_local(self, host: str) -> bool:
        try:
            return host == self._local_ip or ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False

    def _copy_to_guests(
        self, data: bytes, listener: socket.socket, source: tuple[str, int]
    ) -> None:
        """Owner side: pass a datagram from Surge XT on to the servers that share this port."""
        if not self._guests or source[0] != self._peer or data.startswith(_RELAY_PREFIX):
            return
        now = time.monotonic()
        with self._guests_lock:
            for guest in [guest for guest, expires in self._guests.items() if expires <= now]:
                del self._guests[guest]
            guests = list(self._guests)
        for guest in guests:
            # A send can fail for a guest that has gone. Only its lease running out drops it.
            with contextlib.suppress(OSError):
                listener.sendto(data, guest)

    def _guest_said(
        self, source: tuple[str, int], address: str, args: tuple[object, ...]
    ) -> tuple[object, ...] | None:
        """Owner side: list, renew or drop a server that wants copies. Returns the answer."""
        if not self._is_local(source[0]):
            return None
        now = time.monotonic()
        with self._guests_lock:
            if address == _RELAY_BYE:
                self._guests.pop(source, None)
                return None
            if address != _RELAY:
                return None
            if args != (self._peer, self._config.osc_send_port):
                return (
                    _RELAY_REFUSED,
                    f"it controls the Surge XT at {self._peer}:{self._config.osc_send_port}.",
                )
            for guest in [guest for guest, expires in self._guests.items() if expires <= now]:
                del self._guests[guest]
            if source not in self._guests and len(self._guests) >= _RELAY_GUESTS:
                return (_RELAY_REFUSED, f"{_RELAY_GUESTS} servers already share it.")
            self._guests[source] = now + _RELAY_LEASE_SECONDS
        return (_RELAY_OK, _RELAY_LEASE_SECONDS)

    def _owner_said(self, address: str, args: tuple[object, ...]) -> None:
        """Guest side: the owner answered a request, or is closing."""
        if address == _RELAY_BYE:
            # Replies stop now. Reads wait until this server owns the port or has a new owner.
            self._ready.clear()
            self._owner_left = True
            self._wake.set()
            with self._condition:
                self._handovers += 1
                self._condition.notify_all()
        elif address == _RELAY_OK:
            self._refusal = None
        elif address == _RELAY_REFUSED:
            self._refusal = str(args[0]) if args else "no reason given."
        else:
            return
        self._answered.set()

    def _on_message(
        self, peer: tuple[str, int], address: str, *args: object
    ) -> tuple[object, ...] | None:
        """Route one decoded message. A returned tuple is sent back to the sender."""
        source = (peer[0], peer[1])
        owner = self._owner
        if owner is not None:
            # A guest hears Surge XT only through the owner, which has checked the sender.
            if source == owner:
                if address.startswith(_RELAY):
                    self._owner_said(address, args)
                else:
                    self._on_synth_message(address, args)
        elif address.startswith(_RELAY):
            return self._guest_said(source, address, args)
        elif peer[0] == self._peer:
            self._on_synth_message(address, args)
        return None

    def _is_news(self, address: str, args: tuple[object, ...]) -> bool:
        """False when a state message repeats what this listener last saw at that address.

        Servers that share a reply port hear each other's readback, and that is not a change.
        """
        if address != "/patch" and not address.startswith(_STATE_PREFIXES):
            return True
        values = _comparable(address, args)
        return self._remember(address, values) != values

    def _remember(self, address: str, values: tuple[object, ...]) -> tuple[object, ...] | None:
        """Store the latest values seen at an address and return the ones they replace."""
        previous = self._observed.pop(address, None)
        self._observed[address] = values
        if len(self._observed) > _OBSERVED_LIMIT:
            self._observed.popitem(last=False)
        return previous

    def _on_synth_message(self, address: str, args: tuple[object, ...]) -> None:
        with self._condition:
            if address == "/patch/load" and args and isinstance(args[0], str) and args[0]:
                self._patch_revision += 1
                self._last_patch = args[0]
                self._condition.notify_all()
            active = self._active
            if active is None or not _matches(active.address, address):
                reportable = address in ("/patch", "/patch/load", "/error") or address.startswith(
                    ("/mod/", *_STATE_PREFIXES)
                )
                if reportable and self._is_news(address, args):
                    self._sequence += 1
                    self._events.append((self._sequence, OscReply(address, args), "push"))
                    self._condition.notify_all()
                return
            if address == "/patch" or address.startswith(_STATE_PREFIXES):
                # Each answer to this server's own query is a reading of that address, in a
                # full dump too. A reading that differs from the last one is a change.
                values = _comparable(address, args)
                previous = self._remember(address, values)
                if previous is not None and previous != values:
                    self._sequence += 1
                    self._events.append((self._sequence, OscReply(address, values), "readback"))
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
            listener = self._server
            if listener is not None:
                listener.shutdown()
                # An owner tells its guests, so that one of them binds the port at once. A guest
                # gives its place on the owner's list back.
                farewell = build_msg(_RELAY_BYE).dgram
                with self._guests_lock:
                    others = [self._owner] if self._owner else list(self._guests)
                for other in others:
                    with contextlib.suppress(OSError):
                        listener.socket.sendto(farewell, other)
                listener.server_close()
                self._server = None
            with self._guests_lock:
                self._guests.clear()
            self._wake.set()
            self._ready.set()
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
            # A read sent just before a handover can be answered to a port nobody holds. If the
            # port changed hands while this read had no answer, it is sent again.
            while True:
                if not self.listen_error and not self._ready.wait(deadline - time.monotonic()):
                    result.replies.append(
                        OscReply(
                            "/error",
                            ("The OSC reply port is changing hands between servers. Try again.",),
                        )
                    )
                    return result
                with self._condition:
                    if time.monotonic() >= deadline:
                        result.replies.append(
                            OscReply("/error", ("OSC query deadline expired before send.",))
                        )
                        return result
                    if self.listen_error:
                        result.replies.append(OscReply("/error", (self.listen_error,)))
                        return result
                    handovers = self._handovers
                    self._active = result
                    try:
                        self.send(f"/q{target}", *args)
                        while True:
                            if not result.replies and self._handovers != handovers:
                                break
                            end = (
                                min(deadline, self._last_reply + quiet)
                                if result.replies
                                else deadline
                            )
                            remaining = end - time.monotonic()
                            if remaining <= 0 or len(result.replies) > _BULK_LIMIT:
                                break
                            self._condition.wait(remaining)
                        if not result.replies and self._owner is not None:
                            # Silence may mean the owner is gone. Have the lease checked now.
                            self._wake.set()
                    finally:
                        self._active = None
                    if result.replies or self._handovers == handovers:
                        break
        finally:
            self._query_lock.release()
        return result

    def ping(self) -> QueryResult:
        return self.query("/patch")
