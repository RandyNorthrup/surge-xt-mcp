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


def test_user_patch_paths_and_pages(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from surge_xt_mcp import server

    monkeypatch.setattr(patches, "user_patches_dir", lambda: tmp_path)
    monkeypatch.setattr(
        patches, "default_patch_roots", lambda: [patches.PatchRoot(tmp_path, "user")]
    )
    for name in ("A", "B", "C"):
        (tmp_path / f"{name}.fxp").touch()
    assert patches.patch_path("bass.v2.FXP", True) == tmp_path / "bass.v2.fxp"
    assert not server.save_patch("../escape")["ok"]
    assert server.load_patch(path="missing")["ok"] is False
    page = server.list_patches(limit=2)
    assert page["count"] == 2 and page["next_offset"] == 2
    assert server.list_patches(offset=2)["patches"][0]["name"] == "C"
    assert server.list_patches(offset=-1)["ok"] is False
    monkeypatch.setenv("SURGE_OSC_TIMEOUT", "inf")
    assert ServerConfig.from_env().osc_timeout == 2.0


def test_portable_roots(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("SURGE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SURGE_USER_PATCH_DIR", str(tmp_path / "user"))
    assert patches.user_patches_dir() == tmp_path / "user"
    assert patches.default_patch_roots()[0].path == tmp_path / "data" / "patches_factory"


def test_tuning_library(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from surge_xt_mcp import server

    monkeypatch.setenv("SURGE_DATA_DIR", str(tmp_path))
    assert not server.list_tunings()["ok"]
    lib = tmp_path / "tuning_library"
    lib.mkdir()
    for name in ("Standard.kbm", "Just.scl", "notes.txt"):
        (lib / name).touch()
    assert server.list_tunings(kind="scl")["tunings"] == [
        {"name": "Just", "kind": "scl", "path": str(lib / "Just.scl")}
    ]
    assert server.list_tunings(limit=1)["next_offset"] == 1


def test_xdg_user_library_follows_synth_paths(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    assert patches._linux_user_patches(tmp_path) == tmp_path / ".Surge XT" / "Patches"
    (tmp_path / "Documents").mkdir()
    assert patches._linux_user_patches(tmp_path) == tmp_path / "Documents" / "Surge XT" / "Patches"
    (config / "user-dirs.dirs").write_text('XDG_DOCUMENTS_DIR="$HOME/Studio docs"', encoding="utf8")
    assert (
        patches._linux_user_patches(tmp_path) == tmp_path / "Studio docs" / "Surge XT" / "Patches"
    )
