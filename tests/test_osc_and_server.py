"""OSC round-trip against a fake Surge XT, plus MCP tool registry checks."""

import asyncio
import concurrent.futures
import socket
import threading
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from pythonosc.udp_client import SimpleUDPClient

from surge_xt_mcp import server
from surge_xt_mcp.config import ServerConfig
from surge_xt_mcp.osc_client import OscReply, QueryResult, SurgeOscClient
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
        self.reply = SimpleUDPClient("127.0.0.1", self.out_port)
        self.note_on = threading.Event()
        self.note_off = threading.Event()
        self.received: list[tuple[str, tuple[object, ...]]] = []
        dispatcher = Dispatcher()
        dispatcher.set_default_handler(self._handle)
        self._server = ThreadingOSCUDPServer(("127.0.0.1", self.in_port), dispatcher)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def _handle(self, address: str, *args: object) -> None:
        self.received.append((address, tuple(args)))
        reply = self.reply
        if address == "/mnote/rel":
            self.note_off.set()
        if address == "/mnote":
            self.note_on.set()
        if address == "/q/all_params":
            reply.send_message("/doc/param/fx/a/1/type", ["Type", "int", "0", "55"])
            reply.send_message("/param/fx/a/1/type", [1.0, "Delay"])
            reply.send_message("/param/macro/1", [0.2, "Macro"])
        elif address == "/q/all_mods":
            reply.send_message("/mod/mute/a/vlfo_1", ["/param/a/filter/1/cutoff", 1.0])
            reply.send_message("/mod/a/vlfo_1", ["/param/a/filter/1/cutoff", -0.5])
        elif address == "/q/param/unsupported":
            reply.send_message("/error", "No parameter with this address")
        elif address == "/q/param/only-doc":
            reply.send_message("/doc/param/only-doc", ["Value", "int", 0, 5])
        elif address == "/q/patch":
            reply.send_message("/patch", "Factory/Test Patch")
        elif address.startswith("/q/param/"):
            target = address[2:]
            reply.send_message("/param/unrelated", [0.99, "Wrong"])
            reply.send_message(target, [0.42, "1.20 kHz"])
            reply.send_message(f"/doc{target}", ["Cutoff", "float", "-60", "70"])

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self.reply.close()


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
        assert fake.note_on.wait(1)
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

    monkeypatch.setattr(server, "_client", FakeClient(0.415))
    monkeypatch.setattr(server, "_VERIFY_DEADLINE_S", 0.2)
    stale_ok, stale_observed, _ = server._verify("/param/macro/1", 0.42, "float")
    assert not stale_ok and stale_observed == 0.415


def test_render_unavailable_is_honest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from surge_xt_mcp import render

    monkeypatch.setattr(render.importlib.util, "find_spec", lambda _: None)
    assert render_status()["available"] is False
    dest = tmp_path / "unused.wav"
    result = render_notes([60], output_path=str(dest))
    assert result["rendered"] is False and "surgepy" in str(result["reason"])
    assert not dest.exists()


def test_render_worker_failure_preserves_existing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    from surge_xt_mcp import render

    monkeypatch.setattr(render, "render_status", lambda: {"available": True})
    monkeypatch.setattr(
        render.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 9)
    )
    dest = tmp_path / "preview.wav"
    dest.write_bytes(b"previous render")
    result = render_notes([60], output_path=str(dest))
    assert not result["ok"] and "9" in str(result["reason"])
    assert dest.read_bytes() == b"previous render"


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
    assert len(names) == 51
    by_name = {tool.name: tool for tool in tools}
    for tool in tools:
        assert tool.title and tool.annotations is not None, tool.name
        assert tool.annotations.openWorldHint is False
    assert by_name["describe_patch"].annotations.readOnlyHint is True
    assert by_name["set_parameter"].annotations.readOnlyHint is False
    assert by_name["set_parameter"].annotations.destructiveHint is False
    assert by_name["load_patch"].annotations.destructiveHint is True
    read_only = {name for name, tool in by_name.items() if tool.annotations.readOnlyHint}
    assert not read_only & {"play_note", "save_patch", "apply_recipe", "stop_notes"}
    # Some controller numbers are relative, so repeating one is not always harmless.
    assert by_name["send_midi_cc"].annotations.idempotentHint is False
    assert by_name["set_macro"].annotations.idempotentHint is True
    assert {"surge_status", "list_patches", "patch_info", "design_sound"} <= read_only


def test_server_reports_its_own_release(capsys: pytest.CaptureFixture[str]) -> None:
    from surge_xt_mcp import __version__

    options = server.mcp._mcp_server.create_initialization_options()
    assert options.server_version == __version__
    assert options.website_url == server.REPOSITORY_URL
    with pytest.raises(SystemExit) as stopped:
        _run_cli("--version")
    assert stopped.value.code == 0
    assert capsys.readouterr().out.strip() == f"surge-xt-mcp {__version__}"


def _run_cli(*args: str) -> None:
    import sys

    previous = sys.argv
    sys.argv = ["surge-xt-mcp", *args]
    try:
        server.main()
    finally:
        sys.argv = previous


def test_reply_port_recovers_when_another_process_releases_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from surge_xt_mcp import osc_client

    fake = FakeSurge()
    fake.start()
    holder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    holder.bind(("127.0.0.1", fake.out_port))
    monkeypatch.setattr(osc_client, "_REBIND_SECONDS", 0.0)
    osc = SurgeOscClient(
        ServerConfig(osc_send_port=fake.in_port, osc_recv_port=fake.out_port, osc_timeout=1.0)
    )
    try:
        assert osc.listen_error is not None and "second surge-xt-mcp" in osc.listen_error
        blocked = osc.ping()
        assert not blocked.ok and blocked.error_text == osc.listen_error
        holder.close()
        assert osc.ping().first_string() == "Factory/Test Patch"
        assert osc.listen_error is None
    finally:
        holder.close()
        osc.close()
        fake.stop()
    assert osc.listen_error == "OSC client closed."
    assert not osc.ping().ok


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeSurge]:
    fake = FakeSurge()
    fake.start()
    config = ServerConfig(osc_send_port=fake.in_port, osc_recv_port=fake.out_port, osc_timeout=0.45)
    osc = SurgeOscClient(config)
    monkeypatch.setattr(server, "_client", osc)
    monkeypatch.setattr(server, "_config", config)
    try:
        yield fake
    finally:
        osc.close()
        fake.stop()


def test_interleaved_queries_ignore_unrelated_values(peer: FakeSurge) -> None:
    osc = server.client()
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        patch = pool.submit(osc.ping)
        param = pool.submit(osc.query, "/param/a/filter/1/cutoff")
        assert patch.result().first_string() == "Factory/Test Patch"
        assert param.result().first_float() == pytest.approx(0.42)
    assert osc.query("/param/only-doc").first_float() is None
    assert not osc.query("/no-reply", timeout=0.06).ok
    assert server.set_parameter("/param/unsupported", 0.5)["ok"] is False
    assert all(a != "/param/unsupported" for a, _ in peer.received)


def test_live_catalog_fx_and_routes(peer: FakeSurge) -> None:
    first = server.discover_parameters(limit=1)
    assert first["observed"] == 2 and first["next_offset"] == 1
    assert first["parameters"][0]["kind"] == "int"
    assert server.discover_parameters(offset=1)["parameters"][0]["address"] == "/param/macro/1"
    assert server.discover_parameters(search="unheard")["count"] == 0
    assert server.list_effects()["slots"][0]["display"] == "Delay"
    assert server.list_modulations()["routes"] == [
        {"source": "a/vlfo_1", "target": "/param/a/filter/1/cutoff", "muted": True, "depth": -0.5}
    ]


def test_disconnected_reads_and_stale_saves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    osc = SurgeOscClient(
        ServerConfig(osc_send_port=_free_port(), osc_recv_port=_free_port(), osc_timeout=0.05)
    )
    monkeypatch.setattr(server, "_client", osc)
    monkeypatch.setattr(server, "_VERIFY_DEADLINE_S", 0.12)
    monkeypatch.setattr(server, "_config", replace(server._config, patch_timeout=0.12))
    try:
        assert not server.surge_status()["connected"]
        for read in (
            server.discover_parameters,
            server.list_effects,
            server.list_modulations,
            server.get_tuning,
            server.get_wavetable,
            server.random_patch,
        ):
            assert read()["ok"] is False
        target = tmp_path / "saved.fxp"
        header = bytearray(60)
        header[:4], header[8:12], header[16:20], header[56:60] = (
            b"CcnK",
            b"FPCh",
            b"cjs3",
            (4).to_bytes(4, "big"),
        )
        target.write_bytes(header + b"sub3")
        assert server.patches.saved_file_state(target) is not None
        assert not server.save_patch(str(target), user=False, overwrite=True)["saved"]
        assert not server.save_patch(str(target), user=False)["saved"]
        assert target.read_bytes() == header + b"sub3"
    finally:
        osc.close()


def test_documentation_cannot_confirm_parameter_value() -> None:
    result = QueryResult(
        "/param/x",
        [OscReply("/doc/param/x", ("Cutoff", "float", 0, 1)), OscReply("/param/x/extend+", (1.0,))],
    )
    assert result.first_float() is None and result.first_string() is None


@pytest.mark.parametrize(
    ("fn", "args"),
    [
        ("set_filter", {"cutoff": 0.5, "resonance": 2.0}),
        ("set_envelope", {"attack": 0.5, "release": -2}),
        ("apply_recipe", {"steps": [{"address": "/param/macro/1"}]}),
        ("apply_recipe", {"steps": []}),
        ("set_filter", {"scene": "invalid", "cutoff": 0.3}),
        ("set_envelope", {"section": "unknown", "attack": 0.5}),
        ("capture_parameters", {"parameters": []}),
        ("discover_parameters", {"limit": 0}),
        ("set_effect", {"chain": "a", "slot": 1, "effect_type": "Unknown effect"}),
        ("list_tunings", {"kind": "txt"}),
        ("set_effect", {"chain": "bad", "slot": 1, "bypass": True}),
        ("set_parameter_option", {"parameter": "macro_1", "option": "extend", "value": 2}),
        ("set_modulation", {"source": "mw", "target": "macro_1", "depth": 0.5, "mute": True}),
        ("set_wavetable", {"wavetable_id": -1}),
        ("cycle_wavetable", {"direction": "sideways"}),
        ("get_wavetable", {"scene": "c"}),
        ("load_tuning", {"path": "missing.scl"}),
        ("play_frequency", {"hz": 0}),
        ("play_note", {"seconds": float("nan")}),
        ("play_chord", {"notes": ["D4"] * 33}),
        ("play_melody", {"notes": ["D4"] * 256, "note_seconds": -1}),
        ("pitch_bend", {"value": 2}),
        ("send_aftertouch", {"value": 128}),
        ("send_midi_cc", {"controller": 1, "channel": 17, "value": 1}),
    ],
)
def test_invalid_tools_send_nothing(
    fn: str, args: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_client() -> None:
        pytest.fail("Invalid input must be rejected before accessing OSC")

    monkeypatch.setattr(server, "client", unexpected_client)
    assert getattr(server, fn)(**args)["ok"] is False


def test_performance_packets_and_interrupt(peer: FakeSurge) -> None:
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        melody = pool.submit(server.play_melody, ["C4", "D4"], 2.0, 90)
        assert peer.note_on.wait(1)
        assert not server.play_note()["ok"]
        assert server.stop_notes(immediate=True)["delivery"] == "sent"
        assert melody.result(timeout=1)["stopped"]
    assert server.send_midi_cc(64, 127, 16)["verified"] is False
    assert server.pitch_bend(-1, 1)["delivery"] == "sent"
    assert server.send_aftertouch(45, 2, "C4")["ok"]
    assert server.send_aftertouch(11)["ok"]
    assert server.play_frequency(440, 0.05)["ok"]
    server.client().ping()
    midi_id = next(
        args[2] for addr, args in peer.received if addr == "/mnote" and args[:2] == (60.0, 90.0)
    )
    freq_id = next(
        args[2] for addr, args in peer.received if addr == "/fnote" and args[:2] == (440.0, 90.0)
    )
    assert midi_id != freq_id
    for packet in [
        ("/mnote", (60.0, 90.0, midi_id)),
        ("/mnote/rel", (60.0, 0.0, midi_id)),
        ("/allsoundoff", ()),
        ("/cc", (15.0, 64.0, 127.0)),
        ("/pbend", (0.0, -1.0)),
        ("/poly_at", (1.0, 60.0, 45.0)),
        ("/chan_at", (0.0, 11.0)),
        ("/fnote", (440.0, 90.0, freq_id)),
        ("/fnote/rel", (440.0, 0.0, freq_id)),
    ]:
        assert packet in peer.received
    assert not any(a == "/mnote" and args[0] == 62.0 for a, args in peer.received)


def test_partial_recipe_send_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenSender:
        def send(self, address: str, *args: float) -> None:
            if address.endswith("/2"):
                raise OSError("transport closed")

    monkeypatch.setattr(server, "_client", BrokenSender())
    result = server.apply_recipe(
        [{"address": "/param/macro/1", "value": 0.3}, {"address": "/param/macro/2", "value": 0.4}]
    )
    assert not result["ok"] and result["applied"] == [{"address": "/param/macro/1", "value": 0.3}]
    assert "transport closed" in result["error"]


async def test_cancelled_mcp_audition_releases_held_notes(peer: FakeSurge) -> None:
    request = asyncio.create_task(
        server.mcp.call_tool("play_melody", {"notes": ["C4", "D4"], "note_seconds": 5.0})
    )
    assert await asyncio.to_thread(peer.note_on.wait, 1.5)
    request.cancel()
    with pytest.raises(asyncio.CancelledError):
        await request
    assert await asyncio.to_thread(peer.note_off.wait, 1.0)
    started = next(args for a, args in peer.received if a == "/mnote")
    assert ("/mnote/rel", (60.0, 0.0, started[2])) in peer.received
    assert not any(a == "/mnote" and args[0] == 62.0 for a, args in peer.received)


def test_tuning_retries_only_readback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "Concert A.kbm"
    path.touch()

    class DelayedTuning:
        def __init__(self) -> None:
            self.calls = 0
            self.sent: list[tuple[str, str]] = []

        def query(self, address: str, timeout: float | None = None) -> QueryResult:
            self.calls += 1
            if self.calls == 2:
                return QueryResult(address)
            label = "(standard)" if self.calls == 1 else str(path.with_suffix(""))
            return QueryResult(address, [OscReply(address, (label,))])

        def send(self, address: str, value: str) -> None:
            self.sent.append((address, value))

    synth = DelayedTuning()
    monkeypatch.setattr(server, "_client", synth)
    assert server.load_tuning(str(path))["verified"]
    assert synth.calls == 3 and synth.sent == [("/tuning/kbm", str(path.with_suffix("")))]


def test_query_deadline_includes_wait_for_other_request(peer: FakeSurge) -> None:
    osc = server.client()
    first_sent = threading.Event()
    original = osc.send

    def mark_first(address: str, *args: float | str | int) -> None:
        original(address, *args)
        if address == "/q/slow":
            first_sent.set()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(osc, "send", mark_first)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(osc.query, "/slow", 0.6)
            assert first_sent.wait(2)
            try:
                queued = osc.query("/patch", timeout=0.04)
                assert not queued.ok
                assert "waiting" in (queued.error_text or "")
                assert all(address != "/q/patch" for address, _ in peer.received)
            finally:
                peer.reply.send_message("/slow", 1.0)
                first.result(timeout=2)
    assert osc.ping().ok


def test_legacy_patch_query_error_reports_upgrade(monkeypatch: pytest.MonkeyPatch) -> None:
    class OlderSurge:
        listen_error = None

        def ping(self) -> QueryResult:
            return QueryResult("/patch", [OscReply("/error", ("No query available for 'patch'",))])

        def query(self, address: str) -> QueryResult:
            return QueryResult(address)

    monkeypatch.setattr(server, "_client", OlderSurge())
    status = server.surge_status()
    assert status["ok"] is False and status["connected"] is False
    assert "1.3.4" in str(status["hint"]) and "replied" in str(status["hint"])


def test_legacy_notifications_and_typed_tool_results(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class Legacy(FakeSurge):
        macro = 0.125

        def _handle(self, address: str, *args: object) -> None:
            self.received.append((address, args))
            if address == "/q/patch":
                self.reply.send_message("/error", "No query available for 'patch'")
            elif address in ("/q/param/macro/1", "/q/all_params"):
                self.reply.send_message(
                    "/param/macro/1", f"{self.macro * 100:.3f} % {self.macro:.8f} (normalized)"
                )
            elif address == "/param/macro/1":
                self.macro = float(str(args[0]))
            elif address == "/patch/load":
                self.reply.send_message("/patch/load", str(args[0]) + ".fxp")
            elif address == "/patch/incr_category":
                self.reply.send_message("/patch/load", "Factory/Keys/Next.fxp")

    fake = Legacy()
    fake.start()
    osc = SurgeOscClient(
        ServerConfig(osc_send_port=fake.in_port, osc_recv_port=fake.out_port, osc_timeout=0.35)
    )
    monkeypatch.setattr(server, "_client", osc)
    try:
        status = server.surge_status()
        assert (
            status["connected"]
            and status["osc_protocol"] == "legacy_text"
            and status["current_patch"] is None
        )
        assert server.get_parameter("macro_1")["value"] == 0.125
        assert server.set_macro(1, 0.25)["verified"]
        assert server.discover_parameters()["parameters"][0]["value"] == 0.25
        p = tmp_path / "Original.fxp"
        p.touch()
        assert server.load_patch(path=str(p))["confirmation"] == "patch load notification"
        assert server.next_patch(category=True)["current_patch"] == "Factory/Keys/Next.fxp"
        assert not server.pitch_bend(0.5)["ok"]
    finally:
        osc.close()
        fake.stop()


def test_unsolicited_changes_cursor_filter_and_wait(peer: FakeSurge) -> None:
    osc = server.client()
    cursor = server.poll_osc_changes()["next_cursor"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        watched = pool.submit(server.poll_osc_changes, cursor, "/param/", 1, 1.5)
        peer.reply.send_message("/param/external", [0.5, "50 %"])
        event = watched.result(timeout=2)
    assert event["events"] == [
        {"sequence": 1, "address": "/param/external", "args": (0.5, "50 %"), "source": "push"}
    ]
    assert osc.ping().ok
    assert server.poll_osc_changes(event["next_cursor"])["events"] == []
    assert not server.poll_osc_changes("another-process:4")["ok"]
    assert not server.poll_osc_changes(limit=0)["ok"]
    cancelled = threading.Event()
    cancelled.set()
    assert osc.changes("", "/unused", 1, 30, cancelled)["error"] == "Event wait canceled."


def test_unsolicited_ring_reports_eviction_and_paginates(peer: FakeSurge) -> None:
    from surge_xt_mcp.osc_client import _EVENT_HISTORY

    osc = server.client()
    cursor = server.poll_osc_changes()["next_cursor"]
    for i in range(_EVENT_HISTORY + 3):
        osc._on_message(("127.0.0.1", 1234), "/param/macro/1", i)
    first = server.poll_osc_changes(cursor, limit=2)
    assert first["missed"] == 3 and first["more"]
    assert [e["args"][0] for e in first["events"]] == [3, 4]
    rest = server.poll_osc_changes(first["next_cursor"], limit=_EVENT_HISTORY)
    assert not rest["more"] and rest["count"] == _EVENT_HISTORY - 2
    assert rest["events"][-1]["args"] == (_EVENT_HISTORY + 2,)


def test_explicit_watch_reads_and_only_emits_changes(
    peer: FakeSurge, monkeypatch: pytest.MonkeyPatch
) -> None:
    osc = server.client()
    baseline = server.poll_osc_changes(prefix="/patch", watch_address="/patch")
    assert baseline["ok"] and not baseline["events"]
    send = peer.reply.send_message

    def updated(addr: str, value: object) -> None:
        send(addr, "Factory/Updated" if addr == "/patch" else value)

    monkeypatch.setattr(peer.reply, "send_message", updated)
    changed = server.poll_osc_changes(
        baseline["next_cursor"], prefix="/patch", watch_address="/patch"
    )
    assert changed["events"] == [
        {"sequence": 1, "address": "/patch", "args": ("Factory/Updated",), "source": "readback"}
    ]
    assert osc.changes(changed["next_cursor"], "/patch", 1, 0, watch_address="/patch")["count"] == 0
