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


def _fxp(meta: str, encoding: str = "utf8") -> bytes:
    document = f'<?xml version="1.0" encoding="UTF-8"?><patch revision="22">{meta}'
    xml = (document + "<parameters /></patch>").encode(encoding)
    header = bytearray(60)
    header[:4], header[8:12], header[16:20] = b"CcnK", b"FPCh", b"cjs3"
    return bytes(header) + b"sub3" + len(xml).to_bytes(4, "little") + bytes(24) + xml


def test_pack_search_and_offline_patch_details(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from surge_xt_mcp import server

    leads = tmp_path / "Nova Labs" / "Leads"
    leads.mkdir(parents=True)
    (leads / "Comet.fxp").write_bytes(
        _fxp('<meta name="Comet" category="Leads" comment="Mod wheel opens it." author="Ada" />')
    )
    (tmp_path / "Loose.fxp").write_bytes(b"not a patch")
    monkeypatch.setenv("SURGE_PATCH_DIRS", str(tmp_path))
    found = server.list_patches(search="nova", source="extra")["patches"]
    assert [(p["name"], p["category"], p["pack"]) for p in found] == [
        ("Comet", "Leads", "Nova Labs")
    ]
    assert server.list_patches(search="loose", source="extra")["patches"][0]["pack"] == ""
    info = server.patch_info(name="comet")
    assert info["ok"] and info["author"] == "Ada" and info["comment"] == "Mod wheel opens it."
    assert info["pack"] == "Nova Labs" and info["license"] == ""
    assert server.patch_info(path=str(leads / "Comet"))["name"] == "Comet"
    unreadable = server.patch_info(path=str(tmp_path / "Loose.fxp"))
    assert not unreadable["ok"] and "describe_patch" in unreadable["error"]
    # A file cut off after its <meta> element is not reported as a readable patch.
    whole = (leads / "Comet.fxp").read_bytes()
    (leads / "Cut.fxp").write_bytes(whole[: whole.index(b"<parameters")])
    cut = server.patch_info(path=str(leads / "Cut.fxp"))
    assert not cut["ok"] and "Incomplete" in cut["error"]
    # Older patches carry Latin-1 bytes in XML declared as UTF-8. Surge XT loads them.
    (leads / "Micro.fxp").write_bytes(_fxp('<meta name="µcomputer" author="Ada" />', "latin-1"))
    assert server.patch_info(path=str(leads / "Micro.fxp"))["name"] == "µcomputer"
    # A document type could only be there to expand entities. Surge XT never writes one.
    bomb = '<!DOCTYPE p [<!ENTITY a "aaaaaaaaaa">]><meta name="&a;&a;&a;" />'
    (leads / "Bomb.fxp").write_bytes(_fxp(bomb))
    refused = server.patch_info(path=str(leads / "Bomb.fxp"))
    assert not refused["ok"] and "Unrecognized" in refused["error"]
    assert not server.patch_info(path=str(tmp_path / "Missing.fxp"))["ok"]
    assert not server.patch_info(name="zzz-no-match")["ok"]
