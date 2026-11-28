"""Voice identity, scheduling, readback and file resolution through the public tools."""

from __future__ import annotations

import asyncio
import concurrent.futures
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from surge_xt_mcp import catalog, performance, server
from surge_xt_mcp.osc_client import OscReply, QueryResult


class Synth:
    def __init__(self) -> None:
        self.packets: list[tuple[str, tuple[float | str, ...]]] = []
        self.first_on = threading.Event()
        self.folder: dict[str, Path] = {}
        self.tuning = {"scl": "(standard)", "kbm": "(standard)"}
        self.deform = 0.0
        self.algorithm = 0
        self.patch = "Factory/Bass/Sub"
        self.route = 0.35
        self.muted = False

    def send(self, address: str, *args: float | str) -> None:
        self.packets.append((address, args))
        if address in ("/mnote", "/fnote"):
            self.first_on.set()
        if address.endswith("/deform+"):
            self.deform = float(args[0])
        if address.startswith("/tuning/path/"):
            kind = address.split("/")[-1]
            if args[0] == "_reset":
                self.folder.pop(kind, None)
            else:
                self.folder[kind] = Path(str(args[0]))
        if address in ("/tuning/scl", "/tuning/kbm"):
            kind = address.split("/")[-1]
            self.tuning[kind] = str(self.folder[kind] / str(args[0]))
        if address in ("/patch/incr_category", "/patch/decr_category"):
            self.patch = (
                "Factory/Keys/Bell" if address.endswith("incr_category") else "Factory/Bass/Sub"
            )

    def uses_legacy_protocol(self) -> bool:
        return False

    def patch_notification(self, after: int = -1, timeout: float = 0.0) -> tuple[int, str | None]:
        return 0, None

    def ping(self) -> QueryResult:
        return self.query("/patch")

    def query(
        self, address: str, timeout: float | None = None, *, args: tuple[str | float, ...] = ()
    ) -> QueryResult:
        if address == "/patch":
            replies = [OscReply(address, (self.patch,))]
        elif address == "/param/a/vlfo/1/type":
            replies = [OscReply(address, (self.algorithm, "LFO shape"))]
        elif address.startswith("/param/"):
            replies = [OscReply(address, (0.5,)), OscReply(address + "/deform+", (self.deform,))]
        elif address.startswith("/tuning/"):
            replies = [OscReply(address, (self.tuning[address.rsplit("/", 1)[-1]],))]
        else:
            return QueryResult(
                address,
                [
                    OscReply(address, ("/param/other", 0.9)),
                    OscReply(
                        address, (args[0], float(self.muted) if "/mute/" in address else self.route)
                    ),
                ],
            )
        return QueryResult(address, replies)


@pytest.fixture
def synth(monkeypatch: pytest.MonkeyPatch) -> Synth:
    peer = Synth()
    monkeypatch.setattr(server, "_client", peer)
    monkeypatch.setattr(server, "_voices", performance.Voices())
    return peer


def test_unison_independent_voices_and_release_velocity(synth: Synth) -> None:
    first = server.start_note(note="C4", note_id=901)
    second = server.start_note(note="C4")
    assert first["note_id"] == 901 and second["note_id"] != 901
    assert not server.start_note(note="D4", note_id=901)["ok"]
    for parameter, value in (
        ("pitch", -7.0),
        ("pan", 1.0),
        ("timbre", 0.25),
        ("pressure", 0.7),
        ("volume", 2.0),
    ):
        assert server.set_note_expression(901, parameter, value)["delivery"] == "sent"
        assert (f"/ne/{parameter}", (901.0, value)) in synth.packets
    assert server.release_note(901, 85)["ok"]
    assert ("/mnote/rel", (60.0, 85.0, 901.0)) in synth.packets
    assert [v["note_id"] for v in server.held_notes()["voices"]] == [second["note_id"]]
    assert not server.set_note_expression(901, "pan", 0.0)["ok"]
    assert not server.release_note(901)["ok"]
    assert server.stop_notes(immediate=True)["ok"]
    assert server.held_notes()["voices"] == []


def test_explicit_frequency_external_voices_and_id_precision(synth: Synth) -> None:
    assert server.start_note(frequency_hz=432.5, note_id=3001)["ok"]
    assert server.release_note(3001, 12)["ok"]
    assert synth.packets[:2] == [
        ("/fnote", (432.5, 100.0, 3001.0)),
        ("/fnote/rel", (432.5, 12.0, 3001.0)),
    ]
    assert server.set_note_expression(777, "volume", 0.0, external=True)["ok"]
    assert server.release_note(777, external=True)["ok"]
    for value in (0, -1, 2**24 + 1, 2**31):
        assert not server.start_note(note=59, note_id=value)["ok"]
    assert not server.start_note(note="C3", frequency_hz=220)["ok"]
    assert not server.start_note(note="Z3")["ok"]
    assert not server.start_note(frequency_hz=float("nan"))["ok"]
    assert len(synth.packets) == 4


def test_timed_audition_preserves_colliding_held_id(synth: Synth) -> None:
    server.start_note(note="D4", note_id=60)
    assert server.play_note("C4", seconds=0.05)["ok"]
    assert [row["note_id"] for row in server.held_notes()["voices"]] == [60]
    assert synth.packets[1][1][2] != 60 and synth.packets[2][1][2] == synth.packets[1][1][2]
    assert server.release_note(60)["ok"]


def test_phrase_orders_simultaneous_events_and_releases_individually(synth: Synth) -> None:
    events = [
        {
            "note": "C4",
            "at": 0,
            "duration": 0.05,
            "release_velocity": 77,
            "expression": [
                {"at": 0, "parameter": "pan", "value": 0.2},
                {"at": 0.02, "parameter": "pitch", "value": 2.0},
            ],
        },
        {"frequency_hz": 330, "at": 0, "duration": 0.1, "velocity": 83},
        {"note": "G4", "at": 0.05, "duration": 0.05},
    ]
    result = server.play_performance(events, bpm=120)
    assert result["ok"] and result["events_processed"] == 8 and not result["stopped"]
    assert [a for a, _ in synth.packets] == [
        "/mnote",
        "/fnote",
        "/ne/pan",
        "/ne/pitch",
        "/mnote/rel",
        "/mnote",
        "/fnote/rel",
        "/mnote/rel",
    ]
    first, other = synth.packets[0][1][-1], synth.packets[1][1][-1]
    assert first != other and synth.packets[4][1] == (60.0, 77.0, first)
    assert server.held_notes()["voices"] == []


@pytest.mark.parametrize(
    "entry",
    [
        {"note": "X4", "duration": 1},
        {"frequency_hz": 0, "duration": 1},
        {"note": 60, "duration": 0},
        {"note": 60, "at": -1, "duration": 1},
        {"note": 60, "duration": 1, "expression": [{"at": 1, "parameter": "pan", "value": 0.5}]},
        {
            "note": 60,
            "duration": 1,
            "expression": [{"at": 0, "parameter": "volume", "value": 4.01}],
        },
        {
            "note": 60,
            "duration": 1,
            "expression": [{"at": 0, "parameter": "pan", "value": float("nan")}],
        },
        {"note": 60, "duration": 1, "typo": True},
        {"note": 60, "duration": 1, "velocity": 0},
    ],
)
def test_phrase_prevalidates_entire_score(entry: dict[str, object], synth: Synth) -> None:
    result = server.play_performance([{"note": 60, "duration": 1}, entry])
    assert not result["ok"] and "Score note 2" in result["error"] and not synth.packets


async def test_cancel_phrase_releases_only_its_voices(synth: Synth) -> None:
    assert server.start_note(note="D4", note_id=901)["ok"]
    synth.first_on.clear()
    req = asyncio.create_task(
        server.mcp.call_tool(
            "play_performance",
            {"notes": [{"note": 60, "duration": 16}, {"note": 62, "at": 8, "duration": 3}]},
        )
    )
    assert await asyncio.to_thread(synth.first_on.wait, 1.5)
    req.cancel()
    with pytest.raises(asyncio.CancelledError):
        await req
    for _ in range(100):
        if not server.held_notes()["timed_playback"]:
            break
        await asyncio.sleep(0.01)
    assert [row["note_id"] for row in server.held_notes()["voices"]] == [901]
    assert [a for a, _ in synth.packets] == ["/mnote", "/mnote", "/mnote/rel"]
    server.release_note(901)


def test_phrase_stop_and_late_event(synth: Synth) -> None:
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        f = pool.submit(
            server.play_performance,
            [{"note": "C4", "duration": 12}, {"note": "G4", "at": 8, "duration": 1}],
        )
        assert synth.first_on.wait(1.5)
        server.stop_notes()
        assert f.result(timeout=1)["stopped"] is True
    assert sum(a == "/mnote" for a, _ in synth.packets) == 1
    assert server.held_notes()["voices"] == []


def test_only_patch_in_category_preserves_notes(
    tmp_path: Path, synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SURGE_USER_PATCH_DIR", str(tmp_path))
    folder = tmp_path / "Solo"
    folder.mkdir()
    only = folder / "Solo.v2.fxp"
    only.touch()
    (folder / "notes.txt").touch()
    synth.patch = str(only.with_suffix(""))
    server.start_note(note="C4", note_id=1101)
    for reverse in (False, True):
        result = server.next_patch(previous=reverse)
        assert not result["ok"] and "only one patch" in str(result["error"])
    assert len(synth.packets) == 1 and server.held_notes()["voices"][0]["note_id"] == 1101
    other = folder / "Other.fxp"
    other.touch()
    assert server.patches.category_step(Path(synth.patch), previous=False) == other
    assert server.patches.category_step(folder / "Unknown", previous=False) is None
    for name in ("Pad 02", "Pad 10", "pad 2", "PAD 1"):
        (folder / (name + ".fxp")).touch()
    members = [
        other,
        *(folder / (n + ".fxp") for n in ("Pad 02", "PAD 1", "pad 2", "Pad 10")),
        only,
    ]
    for index, member in enumerate(members):
        assert (
            server.patches.category_step(member, previous=False)
            == members[(index + 1) % len(members)]
        )
        assert server.patches.category_step(member, previous=True) == members[index - 1]


def test_browse_rejects_extension_only_change(
    synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "_config", replace(server._config, patch_timeout=0.02))
    monkeypatch.setattr(
        synth, "send", lambda *args: setattr(synth, "patch", "Factory/Bass/Sub.fxp")
    )
    assert not server.next_patch()["ok"]


def test_remote_patch_names_follow_synth_platform() -> None:
    windows = server.patches.reported_patch(r"C:\Library\Pads\Halo", local=False)
    assert windows == server.patches.reported_patch("c:/library/Pads/Halo.fxp", local=False)
    assert (
        windows.parent != server.patches.reported_patch(r"C:\Library\Keys\Halo", local=False).parent
    )
    assert server.patches.reported_patch(
        "/presets/a", local=False
    ) != server.patches.reported_patch("/presets/A", local=False)
    double = server.patches.reported_patch("/presets/A.fxp.fxp", local=False)
    assert server.patches.matches_reported_patch("/presets/A.fxp", double, local=False)
    assert not server.patches.matches_reported_patch("/presets/A", double, local=False)


def test_category_readback_requires_a_new_directory(
    synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert server.next_patch(category=True)["current_patch"] == "Factory/Keys/Bell"
    assert server.next_patch(previous=True, category=True)["current_patch"] == "Factory/Bass/Sub"
    monkeypatch.setattr(synth, "send", lambda *args: setattr(synth, "patch", "Factory/Bass/Other"))
    monkeypatch.setattr(server, "_config", replace(server._config, patch_timeout=0.02))
    assert not server.next_patch(category=True)["verified"]


@pytest.mark.parametrize("kind", ["scl", "kbm"])
def test_tuning_folder_effect_reset_and_validation(tmp_path: Path, synth: Synth, kind: str) -> None:
    assert server.set_tuning_folder(kind, str(tmp_path))["verified"] is False
    assert server.load_tuning(f"my.tuning.{kind}", use_default_folder=True)["observed"] == str(
        tmp_path / "my.tuning"
    )
    assert server.set_tuning_folder(kind, reset=True)["ok"]
    n = len(synth.packets)
    assert not server.set_tuning_folder(kind, str(tmp_path), reset=True)["ok"]
    assert not server.set_tuning_folder(kind, str(tmp_path / "absent"))["ok"]
    assert not server.set_tuning_folder("wav", str(tmp_path))["ok"]
    assert not server.load_tuning("../outside.scl", use_default_folder=True)["ok"]
    assert len(synth.packets) == n


def test_deform_modes_depend_on_algorithm(synth: Synth) -> None:
    address = "/param/a/vlfo/1/deform"
    assert server.get_parameter(address)["deform_modes"] == {0: "Type 1", 1: "Type 2", 2: "Type 3"}
    assert server.set_parameter_option(address, "deform", 2)["observed"] == 2
    synth.algorithm = 5
    assert not server.set_parameter_option(address, "deform", 2)["ok"]
    assert not server.set_parameter_option(address, "deform", 2**31)["ok"]
    assert synth.packets == [(address + "/deform+", (2.0,))]
    assert catalog.deform_modes("/param/fx/send/1/param3", 1)[4] == "Hard clip +18 dBFS"
    assert catalog.deform_modes("/param/b/osc/1/param2", 9)[34] == "1x, sinc"
    assert catalog.deform_modes("/param/b/osc/1/param3", 8)[3074].startswith("Sine")
    assert catalog.deform_modes("/param/b/mixer/rm2x3/volume", None)[12] == "XOR 9 gradients 4"


def test_individual_modulation_uses_source_target_and_index(synth: Synth) -> None:
    r = server.get_modulation("vlfo_2", "osc_pitch", scene="b", osc=3, index=1)
    assert r == {
        "ok": True,
        "source": "b/vlfo_2/1",
        "target": "/param/b/osc/3/pitch",
        "depth": 0.35,
        "muted": False,
    }
    assert not server.get_modulation("absent", "osc_pitch")["ok"]
    assert not server.get_modulation("vlfo_2", "osc_pitch", index=-1)["ok"]


def test_standard_tuning_reports_partial_change(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def load(path: str) -> dict[str, object]:
        calls.append(Path(path).suffix)
        if calls == [".scl"]:
            return {"ok": True, "observed": "12-tone-equal"}
        return {"ok": False, "error": "mapping unavailable"}

    monkeypatch.setattr(server, "load_tuning", load)
    assert server.set_standard_tuning() == {
        "ok": False,
        "verified": False,
        "applied": ["12-tone-equal"],
        "error": "mapping unavailable",
    }
    assert calls == [".scl", ".kbm"]


def test_patch_change_releases_held_notes(synth: Synth) -> None:
    assert server.start_note(note="A3", note_id=1001)["ok"]
    assert server.next_patch(category=True)["ok"]
    assert synth.packets == [
        ("/mnote", (57.0, 100.0, 1001.0)),
        ("/mnote/rel", (57.0, 0.0, 1001.0)),
        ("/patch/incr_category", ()),
    ]
    assert server.held_notes()["voices"] == []


def test_native_user_save_keeps_existing_destination(tmp_path: Path) -> None:
    from surge_xt_mcp import patches

    staged = tmp_path / "staged.fxp"
    target = tmp_path / "sound.fxp"
    staged.write_bytes(b"new")
    target.write_bytes(b"old")
    with pytest.raises(FileExistsError):
        patches.publish_patch(staged, target, False)
    assert target.read_bytes() == b"old"
    patches.publish_patch(staged, target, True)
    assert target.read_bytes() == b"new"


@pytest.mark.parametrize(
    ("wire", "expected"),
    [
        ("41.957 % 0.41957000 (normalized)", (0.41957, "41.957 %", "float")),
        ("12", (12.0, "12", "discrete")),
        ("no", (0.0, "no", "bool")),
        ("yes", (1.0, "yes", "bool")),
        ("bad", None),
        ("loud nan (normalized)", None),
        ("loud 2 (normalized)", None),
    ],
)
def test_legacy_text_decode(wire: str, expected: object) -> None:
    from surge_xt_mcp.osc_client import legacy_parameter

    assert legacy_parameter((wire,)) == expected


def test_legacy_tuning_sends_once_and_preserves_confirmation_semantics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Legacy(Synth):
        def query(
            self, address: str, timeout: float | None = None, *, args: tuple[str | float, ...] = ()
        ) -> QueryResult:
            return QueryResult(address, [OscReply("/error", ("No query available for 'tuning'",))])

        def send(self, address: str, *args: float | str) -> None:
            self.packets.append((address, args))

    old = Legacy()
    monkeypatch.setattr(server, "_client", old)
    assert not server.set_tuning_folder("scl", str(tmp_path))["verified"]
    r = server.set_standard_tuning()
    assert r["ok"] and not r["verified"]
    assert [a for a, _ in old.packets] == ["/tuning/path/scl", "/tuning/scl", "/tuning/kbm"]


def test_raw_option_capture_edit_and_recipe_restore(synth: Synth) -> None:
    address = "/param/a/highpass/deform+"
    snapshot = server.capture_parameters([address])
    assert snapshot["ok"] and snapshot["steps"][0]["value"] == 0
    assert server.set_parameter(address, 3)["verified"]
    assert server.get_parameter(address)["value"] == 3
    packet_count = len(synth.packets)
    assert not server.apply_recipe([{"address": address, "value": 4}])["ok"]
    assert len(synth.packets) == packet_count
    assert server.apply_recipe(snapshot["steps"])["ok"]
    assert server.get_parameter(address)["value"] == 0
    assert catalog.resolve_address("/param/a/highpass/invented+") is None


def test_failed_performance_releases_previously_started_voices(
    synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    send = synth.send

    def fail_second(address: str, *args: float | str) -> None:
        if address == "/fnote":
            raise OSError("interrupted transport")
        send(address, *args)

    monkeypatch.setattr(synth, "send", fail_second)
    result = server.play_performance(
        [{"note": "C4", "duration": 2}, {"frequency_hz": 440, "duration": 1}]
    )
    assert not result["ok"] and result["events_processed"] == 1
    assert [a for a, _ in synth.packets] == ["/mnote", "/mnote/rel"] and not server.held_notes()[
        "voices"
    ]


def test_background_score_can_stop_without_interrupting_manual_voice(synth: Synth) -> None:
    assert server.start_note(note=60, note_id=17)["ok"]
    synth.first_on.clear()
    run = server.play_performance([{"note": 60, "duration": 120}], background=True)
    assert run["delivery"] == "scheduled" and synth.first_on.wait(1)
    rid = run["performance_id"]
    assert server.performance_status(rid)["state"] == "playing"
    assert not server.stop_performance("wrong-id")["ok"]
    finished = server.stop_performance(rid)
    assert finished["state"] == "stopped" and finished["events_processed"] == 1
    assert [v["note_id"] for v in server.held_notes()["voices"]] == [17]
    assert not any(a == "/allnotesoff" for a, _ in synth.packets)
    server.release_note(17)
    assert server.stop_performance(rid)["state"] == "stopped"


def test_background_completion_and_stale_id(synth: Synth) -> None:
    import time

    run = server.play_performance([{"note": 69, "duration": 0.05}], background=True)
    deadline = time.monotonic() + 2
    while server.performance_status()["state"] == "playing":
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert server.performance_status(run["performance_id"])["state"] == "completed"
    assert server.play_performance([{"note": 70, "duration": 0.01}])["ok"]
    assert not server.performance_status(run["performance_id"])["ok"]


def test_panic_orders_release_before_hard_cut_even_without_reply(
    synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = []

    def send(address: str, *args: float) -> None:
        trace.append(address)

    def query(address: str, timeout: float | None = None) -> QueryResult:
        trace.append("read " + address)
        assert timeout is not None and 0 < timeout <= 0.1
        return QueryResult(address)

    monkeypatch.setattr(synth, "send", send)
    monkeypatch.setattr(synth, "query", query)
    assert server.stop_notes(immediate=True)["delivery"] == "sent"
    assert trace == ["/allnotesoff", "read /param/macro/1", "/allsoundoff"]


def test_frequency_domain_matches_surge_wire_limits(synth: Synth) -> None:
    assert server.play_frequency(440 * 2 ** (-69 / 12), seconds=0.05)["ok"]
    assert server.start_note(frequency_hz=performance.MAX_HZ)["ok"]
    assert not server.start_note(frequency_hz=1e300)["ok"]
    assert not server.play_frequency(8.17)["ok"]
    assert not server.play_frequency(12544.0)["ok"]
    server.stop_notes()


def test_modulation_listing_source_roundtrips(synth: Synth) -> None:
    assert server.get_modulation("b/vlfo_2/1", "osc_pitch", osc=3) == server.get_modulation(
        "vlfo_2", "osc_pitch", scene="b", index=1, osc=3
    )
    assert not server.get_modulation("b/vlfo_2/1", "osc_pitch", index=2)["ok"]


def test_same_path_reload_requires_two_observed_transitions(
    tmp_path: Path, synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "Bass.v2.fxp"
    target.write_bytes(b"test patch bytes")
    synth.patch = str(target.with_suffix(""))
    loads = []

    def load(addr: str, path: str) -> None:
        assert addr == "/patch/load"
        assert Path(path + ".fxp").read_bytes() == target.read_bytes()
        loads.append(path)
        synth.patch = path

    monkeypatch.setattr(synth, "send", load)
    assert server.load_patch(path=str(target))["verified"]
    assert len(loads) == 2 and loads[0] != loads[1] and loads[1] == str(target.with_suffix(""))
    assert not Path(loads[0] + ".fxp").exists()


def test_same_path_stale_response_never_confirms_reload(
    tmp_path: Path, synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "Pad.fxp"
    target.touch()
    synth.patch = str(target.with_suffix(""))
    monkeypatch.setattr(server, "_config", replace(server._config, patch_timeout=0.02))
    r = server.load_patch(path=str(target))
    assert not r["ok"] and not r["verified"]


def test_retriggered_audition_uses_distinct_ids_during_release_tails(synth: Synth) -> None:
    assert server.play_melody(["C4", "C4"], note_seconds=0.05)["ok"]
    first, off, second, off_again = [args for _, args in synth.packets]
    assert first[:2] == second[:2] == (60.0, 95.0)
    assert first[2] != second[2] and first[2] == off[2] and second[2] == off_again[2]


def test_metadata_named_save_uses_complete_snapshot_when_host_omits_file(
    tmp_path: Path, synth: Synth, monkeypatch: pytest.MonkeyPatch
) -> None:
    from surge_xt_mcp import patches

    root = tmp_path / "Patches"
    monkeypatch.setattr(patches, "user_patches_dir", lambda: root)
    monkeypatch.setattr(server, "_VERIFY_DEADLINE_S", 0.05)
    payload = b'<patch><meta name="Glass &amp; Air" category="Pads/Soft"/></patch>'
    chunk = b"sub3" + len(payload).to_bytes(4, "little") + bytes(24) + payload
    header = bytearray(60)
    header[:4], header[8:12], header[16:20], header[56:60] = (
        b"CcnK",
        b"FPCh",
        b"cjs3",
        len(chunk).to_bytes(4, "big"),
    )

    def save(address: str, *args: str) -> None:
        if args:
            Path(args[0] + ".fxp").write_bytes(header + chunk)

    monkeypatch.setattr(synth, "send", save)
    out = server.save_patch(overwrite=True)
    target = root / "Pads/Soft/Glass & Air.fxp"
    assert (
        out["verified"]
        and out["via"] == "metadata snapshot"
        and target.read_bytes() == header + chunk
    )
    assert not server.save_patch()["ok"]
    unsafe = tmp_path / "invalid.fxp"
    unsafe.write_bytes((header + chunk).replace(b"Pads/Soft", b"../escape"))
    with pytest.raises(ValueError):
        patches.metadata_destination(unsafe)


@pytest.mark.parametrize("imported", ["/factory/Keys/Glass.fxp", "C:/Studio/Keys/Glass.fxp"])
def test_daw_absolute_patch_name_is_confined_to_user_library(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, imported: str
) -> None:
    from surge_xt_mcp import patches

    monkeypatch.setattr(patches, "user_patches_dir", lambda: tmp_path)
    xml = f'<patch><meta name="{imported}" category="Drag &amp; Drop"/></patch>'.encode()
    snapshot = tmp_path / "snapshot.fxp"
    snapshot.write_bytes(bytes(60) + b"sub3" + len(xml).to_bytes(4, "little") + bytes(24) + xml)
    target, native_safe = patches.metadata_destination(snapshot)
    assert target == tmp_path / "Drag & Drop" / "Glass.fxp"
    assert not native_safe
