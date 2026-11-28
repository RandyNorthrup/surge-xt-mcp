"""Client protocol checks. The opt-in synth test requires a disposable Surge instance."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
import wave
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client


def _python() -> str:
    return os.environ.get("SURGE_TEST_SERVER_PYTHON", sys.executable)


@asynccontextmanager
async def session(transport: str, env: dict[str, str]) -> AsyncIterator[ClientSession]:
    args = ["-m", "surge_xt_mcp", "--transport", transport]
    if transport == "stdio":
        async with (
            stdio_client(StdioServerParameters(command=_python(), args=args, env=env)) as streams,
            ClientSession(*streams) as remote,
        ):
            await remote.initialize()
            yield remote
        return
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with subprocess.Popen(
        [_python(), *args],
        env={
            **os.environ,
            **env,
            "MCP_HTTP_HOST": "127.0.0.1",
            "MCP_HTTP_PUBLIC_HOST": "studio.example",
            "MCP_HTTP_PORT": str(port),
        },
    ) as proc:
        try:
            deadline = time.monotonic() + 15
            while True:
                try:
                    _, writer = await asyncio.open_connection("127.0.0.1", port)
                except OSError:
                    if proc.poll() is not None or time.monotonic() >= deadline:
                        pytest.fail("HTTP MCP server did not start")
                    await asyncio.sleep(0.05)
                else:
                    writer.close()
                    await writer.wait_closed()
                    break
            async with (
                httpx.AsyncClient(headers={"Host": f"studio.example:{port}"}, timeout=15) as http,
                streamable_http_client(f"http://127.0.0.1:{port}/mcp", http_client=http) as (
                    read,
                    write,
                    _,
                ),
                ClientSession(read, write) as remote,
            ):
                await remote.initialize()
                yield remote
        finally:
            proc.terminate()
            proc.wait(timeout=10)


async def call(remote: ClientSession, tool_name: str, **args: object) -> dict[str, Any]:
    result = await remote.call_tool(tool_name, args)
    assert not result.isError, result.content
    assert result.structuredContent is not None, result.content
    return result.structuredContent


@pytest.mark.parametrize("transport", ["stdio", "http"])
async def test_protocol_workflows(transport: str, tmp_path: Path) -> None:
    (tmp_path / "Copper.fxp").touch()
    async with session(transport, {"SURGE_PATCH_DIRS": str(tmp_path)}) as remote:
        names = {t.name for t in (await remote.list_tools()).tools}
        assert {
            "discover_parameters",
            "capture_parameters",
            "list_effects",
            "get_tuning",
            "play_frequency",
        } <= names
        assert (await call(remote, "list_patches", source="extra"))["patches"][0][
            "name"
        ] == "Copper"
        assert (await call(remote, "design_sound", description="dark bass"))["title"] == "Bass"
        assert (await call(remote, "play_note", note="H2"))["ok"] is False
        assert (await remote.read_resource("surge://guide")).contents
        assert (await remote.get_prompt("explain_current_patch")).messages


@pytest.mark.skipif(
    os.environ.get("SURGE_TEST_DISPOSABLE") != "1",
    reason="Requires a disposable running Surge XT with explicit OSC ports",
)
async def test_disposable_synth(tmp_path: Path) -> None:
    """This test changes patches and tuning and auditions notes on the selected synth."""
    env = {k: os.environ[k] for k in ("SURGE_OSC_SEND_PORT", "SURGE_OSC_RECV_PORT")}
    for key in ("PYTHONPATH", "SURGE_DATA_DIR", "SURGE_OSC_HOST", "SURGE_OSC_LISTEN_HOST"):
        if key in os.environ:
            env[key] = os.environ[key]
    async with session("stdio", env) as remote:

        async def checked(tool_name: str, **args: object) -> dict[str, Any]:
            result = await call(remote, tool_name, **args)
            assert result.get("ok"), f"{tool_name} returned {result}"
            return result

        assert (await checked("surge_status"))["connected"]
        assert (await call(remote, "surge_doctor"))["surge_found"]
        await checked("load_patch", name="Init Saw")
        catalog = await checked("discover_parameters", include_disabled=True, limit=1)
        assert catalog["observed"] > 500
        effects = await checked("list_effects")
        assert len(effects["slots"]) == 16
        recipe = await call(remote, "design_sound", description="dark punchy reese bass")
        await checked("apply_recipe", steps=recipe["steps"])
        capture = await checked("capture_parameters", parameters=["filter1_cutoff", "macro_1"])
        await checked("set_filter", cutoff=0.75, resonance=0.2)
        await checked("set_envelope", release=0.22)
        await checked("set_macro", number=1, value=0.4)
        await checked("apply_recipe", steps=capture["steps"])
        await checked("set_parameter_option", parameter="filter1_cutoff", option="extend", value=1)
        await checked("set_effect", chain="a", slot=1, effect_type="Delay", bypass=True)
        routes = dict(source="vlfo_1", target="filter1_cutoff", scene="a")
        await checked("set_modulation", **routes, depth=0.3)
        assert any(
            r["target"] == "/param/a/filter/1/cutoff"
            for r in (await checked("list_modulations"))["routes"]
        )
        await checked("set_modulation", **routes, depth=1.0, mute=True)
        await checked("set_modulation", **routes, depth=0.0, mute=True)
        await checked("set_parameter", parameter="osc_type", value=2)
        wt = await checked("get_wavetable")
        if wt["id"] < 0:
            wt = await checked("cycle_wavetable")
        await checked("cycle_wavetable")
        await checked("set_wavetable", wavetable_id=int(wt["id"]))
        for name, args in [
            ("play_note", dict(note="C3", seconds=0.1)),
            ("play_chord", dict(notes=["C3", "Eb3", "G3"], seconds=0.1)),
            ("play_melody", dict(notes=["C3", "D3"], note_seconds=0.1)),
            ("play_frequency", dict(hz=440.0, seconds=0.1)),
            ("send_midi_cc", dict(controller=1, value=0)),
            ("send_aftertouch", dict(value=0)),
            ("pitch_bend", dict(value=0)),
            ("stop_notes", dict(immediate=True)),
        ]:
            assert (await checked(name, **args))["delivery"] == "sent"
        mappings = await checked("list_tunings", search="Concert A", kind="kbm", limit=1)
        await checked("load_tuning", path=mappings["tunings"][0]["path"])
        scale = tmp_path / "MCP test.scl"
        scale.write_text("! test scale\nTest\n2\n700.0\n2/1\n", encoding="ascii")
        await checked("load_tuning", path=str(scale))
        assert "MCP test" in (await checked("get_tuning"))["scale"]
        target = tmp_path / "MCP bass.fxp"
        await checked("save_patch", name=str(target), user=False)
        assert target.read_bytes().startswith(b"CcnK")
        assert not (await call(remote, "save_patch", name=str(target), user=False))["ok"]
        await checked("save_patch", name=str(target), user=False, overwrite=True)
        await checked("next_patch")
        await checked("random_patch")
        await checked("load_patch", path=str(target))
        assert (await checked("get_parameter", parameter="osc_type"))["value"] == 2
        bad = await call(remote, "set_parameter", parameter="/param/missing_control", value=0.5)
        assert not bad["ok"] and "missing_control" in bad["error"]
        if os.environ.get("SURGE_TEST_RENDER") == "1":
            output = tmp_path / "preview.wav"
            rendered = await checked(
                "render_preview",
                notes=["C3", "G3"],
                seconds=0.25,
                patch_path=str(target),
                output_path=str(output),
            )
            assert rendered["rms"] > 0 and not rendered["silent"]
            with wave.open(str(output)) as wav:
                assert (
                    wav.getnchannels(),
                    wav.getsampwidth(),
                    wav.getframerate(),
                    wav.getnframes(),
                ) == (2, 2, 44100, 11025)


def test_cli_doctor_failure_is_json() -> None:
    import json

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as unused:
        unused.bind(("127.0.0.1", 0))
        proc = subprocess.run(
            [
                _python(),
                "-m",
                "surge_xt_mcp",
                "--doctor",
                "--osc-send-port",
                str(unused.getsockname()[1]),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            env={**os.environ, "SURGE_OSC_HOST": "127.0.0.1", "SURGE_OSC_TIMEOUT": "0.1"},
        )
    assert proc.returncode == 1
    state = json.loads(proc.stdout)
    assert state["osc"]["connected"] is False and state["osc"]["hint"]
