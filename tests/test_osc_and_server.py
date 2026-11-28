"""OSC round-trip against a fake Surge XT, plus MCP tool registry checks."""

import socket
import threading

import pytest
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

from surge_xt_mcp.config import ServerConfig
from surge_xt_mcp.osc_client import SurgeOscClient
from surge_xt_mcp.render import render_notes, render_status


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class FakeSurge:
    """Minimal Surge XT OSC double: answers /q/patch and /q/param queries."""

    def __init__(self) -> None:
        self.in_port = _free_port()
        self.out_port = _free_port()
        self.received: list[tuple[str, tuple[object, ...]]] = []
        dispatcher = Dispatcher()
        dispatcher.set_default_handler(self._handle)
        self._server = ThreadingOSCUDPServer(("127.0.0.1", self.in_port), dispatcher)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def _handle(self, address: str, *args: object) -> None:
        self.received.append((address, tuple(args)))
        reply = SimpleUDPClient("127.0.0.1", self.out_port)
        if address == "/q/patch":
            reply.send_message("/patch", "Factory/Test Patch")
        elif address.startswith("/q/param/"):
            target = address[2:]
            reply.send_message(target, [0.42, "1.20 kHz"])
            reply.send_message(f"/doc{target}", ["Cutoff", "float", "-60", "70"])

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def test_osc_query_roundtrip() -> None:
    fake = FakeSurge()
    fake.start()
    config = ServerConfig(osc_send_port=fake.in_port, osc_recv_port=fake.out_port, osc_timeout=1.5)
    osc = SurgeOscClient(config)
    try:
        assert osc.listen_error is None
        patch = osc.ping()
        assert patch.ok
        assert patch.first_string() == "Factory/Test Patch"
        param = osc.query("/param/a/filter/1/cutoff")
        assert param.ok
        assert param.first_float() == pytest.approx(0.42)
        osc.send("/mnote", float(60), float(100))
    finally:
        osc.close()
        fake.stop()
    assert any(addr == "/mnote" for addr, _ in fake.received)


def test_verify_after_write(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """_verify confirms fresh values and honestly reports stale ones."""
    from surge_xt_mcp import server
    from surge_xt_mcp.osc_client import OscReply, QueryResult

    class FakeClient:
        def __init__(self, value: float) -> None:
            self.value = value

        def query(self, address: str, timeout: float | None = None) -> QueryResult:
            return QueryResult(
                address=address,
                replies=[OscReply(address, (self.value, "41.957 %"))],
            )

    monkeypatch.setattr(server, "_client", FakeClient(0.42))
    ok, observed, _display = server._verify("/param/macro/1", 0.42, "float")
    assert ok and observed == 0.42

    monkeypatch.setattr(server, "_client", FakeClient(0.0))
    monkeypatch.setattr(server, "_VERIFY_DEADLINE_S", 0.2)
    stale_ok, stale_observed, _ = server._verify("/param/macro/1", 0.42, "float")
    assert not stale_ok and stale_observed == 0.0


def test_render_unavailable_is_honest() -> None:
    status = render_status()
    # In CI surgepy is absent; the tool must say so, never fake audio.
    if not status["available"]:
        result = render_notes([60], output_path="unused.wav")
        assert result["rendered"] is False
        assert "surgepy" in str(result["reason"])


async def test_mcp_tool_registry() -> None:
    from surge_xt_mcp.server import mcp

    tools = await mcp.list_tools()
    names = {tool.name for tool in tools}
    expected = {
        "surge_status",
        "surge_doctor",
        "list_patches",
        "load_patch",
        "save_patch",
        "get_parameter",
        "set_parameter",
        "design_sound",
        "apply_recipe",
        "play_note",
        "play_chord",
        "render_preview",
        "set_modulation",
    }
    assert expected.issubset(names)
    assert len(names) >= 18
