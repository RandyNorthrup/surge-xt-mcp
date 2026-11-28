"""Patch discovery (temp library) and config parsing."""

from pathlib import Path

from surge_xt_mcp import patches
from surge_xt_mcp.config import ServerConfig


def test_scan_temp_library(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    bass = tmp_path / "Basses"
    bass.mkdir()
    (bass / "Deep Sub.fxp").write_bytes(b"fake")
    (bass / "Reese.fxp").write_bytes(b"fake")
    (tmp_path / "Loose.fxp").write_bytes(b"fake")
    monkeypatch.setenv("SURGE_PATCH_DIRS", str(tmp_path))
    found = patches.scan_patches(source="extra")
    names = {p.name for p in found}
    assert names == {"Deep Sub", "Reese", "Loose"}
    assert patches.find_patch("deep sub") is not None
    assert patches.find_patch("zzz-no-match") is None
    cats = patches.list_categories(source="extra")
    assert any(c["category"] == "Basses" and c["count"] == 2 for c in cats)


def test_config_defaults_and_overrides(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    for key in (
        "SURGE_OSC_HOST",
        "SURGE_OSC_SEND_PORT",
        "SURGE_OSC_RECV_PORT",
        "SURGE_OSC_TIMEOUT",
        "MCP_TRANSPORT",
        "MCP_HTTP_PORT",
    ):
        monkeypatch.delenv(key, raising=False)
    cfg = ServerConfig.from_env()
    assert cfg.osc_send_port == 53280
    assert cfg.osc_recv_port == 53281
    assert cfg.transport == "stdio"
    monkeypatch.setenv("SURGE_OSC_SEND_PORT", "not-a-port")
    assert ServerConfig.from_env().osc_send_port == 53280
    monkeypatch.setenv("SURGE_OSC_SEND_PORT", "60000")
    assert ServerConfig.from_env().osc_send_port == 60000
    monkeypatch.setenv("MCP_TRANSPORT", "http")
    assert ServerConfig.from_env().transport == "http"
