"""Surge XT MCP server.

Run over stdio (default, for Claude Desktop, Cursor, and Claude Code) or
Streamable HTTP (``MCP_TRANSPORT=http``). Live tools talk OSC to a running
Surge XT 1.3+ instance; patch-library and recipe tools also work offline.
"""

from __future__ import annotations

import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from surge_xt_mcp import catalog, patches, recipes, render
from surge_xt_mcp.config import ServerConfig
from surge_xt_mcp.osc_client import QueryResult, SurgeOscClient

INSTRUCTIONS = """You control Surge XT, a free open-source hybrid synthesizer, over OSC.

Workflow: call surge_status first. If Surge XT is unreachable, tell the user to open
Surge XT (standalone or in their DAW), enable OSC In and OSC Out under Menu -> OSC
Settings, and keep the default ports (in 53280, out 53281) unless configured otherwise.
Use design_sound to turn plain-English requests ("dark reese bass", "wide evolving pad")
into inspectable parameter recipes, apply them, then audition with play_note/play_chord.
Parameter values are normalized floats 0.0-1.0; get_parameter returns Surge XT's own
display string (Hz, seconds, percent) so you can reason in real units.
Patch tools browse the installed factory library (about 3,000 patches) plus user patches.
Offline WAV rendering (render_preview) works only when the optional surgepy bindings
are installed; without them, audition live instead and say so plainly."""

_config = ServerConfig.from_env()
_client: SurgeOscClient | None = None

mcp = FastMCP("surge-xt", instructions=INSTRUCTIONS)


def client() -> SurgeOscClient:
    global _client
    if _client is None:
        _client = SurgeOscClient(_config)
    return _client


def _osc_error_hint() -> str:
    return (
        "No reply from Surge XT. Open Surge XT 1.3+, enable OSC In and OSC Out "
        "(Menu -> OSC Settings), and confirm Surge XT OSC In matches "
        f"SURGE_OSC_SEND_PORT ({_config.osc_send_port}) and OSC Out matches "
        f"SURGE_OSC_RECV_PORT ({_config.osc_recv_port})."
    )


@mcp.tool()
def surge_status() -> dict[str, object]:
    """Report server config, OSC reachability, current patch, and render availability."""
    result = client().ping()
    connected = result.ok and result.first_string() is not None
    return {
        "connected": connected,
        "osc_host": _config.osc_host,
        "osc_send_port": _config.osc_send_port,
        "osc_recv_port": _config.osc_recv_port,
        "listen_error": client().listen_error,
        "current_patch": result.first_string() if connected else None,
        "hint": None if connected else _osc_error_hint(),
        "render": render.render_status(),
        "transport": _config.transport,
    }


@mcp.tool()
def surge_doctor() -> dict[str, object]:
    """Diagnose installation: patch roots found, patch counts, OSC settings, and fixes."""
    roots = []
    for root in patches.default_patch_roots():
        exists = root.path.is_dir()
        count = len(patches.scan_patches(source=root.source, limit=100000)) if exists else 0
        roots.append(
            {"source": root.source, "path": str(root.path), "exists": exists, "patches": count}
        )
    status = surge_status()
    return {
        "surge_found": any(bool(r["exists"]) for r in roots),
        "roots": roots,
        "osc": status,
        "setup_steps": [
            "Install Surge XT 1.3+ from https://surge-synthesizer.github.io/",
            "Open Surge XT standalone or as a plugin in your DAW.",
            "Menu -> OSC Settings: enable OSC In (port 53280) and OSC Out (127.0.0.1:53281).",
            "Keep Surge XT open while using live tools; patch browsing works without it.",
        ],
    }


@mcp.tool()
def list_patch_categories(source: str = "") -> dict[str, object]:
    """List patch categories (Basses, Pads, Leads...) with counts. Works offline."""
    return {"categories": patches.list_categories(source=source)}


@mcp.tool()
def list_patches(
    category: str = "", search: str = "", source: str = "", limit: int = 50
) -> dict[str, object]:
    """Browse installed patches. Filters: category, substring search, source
    (factory/thirdparty/user). Works offline; use load_patch to audition one."""
    found = patches.scan_patches(
        category=category, search=search, source=source, limit=min(max(limit, 1), 500)
    )
    return {
        "count": len(found),
        "patches": [
            {"name": p.name, "category": p.category, "source": p.source, "path": p.path}
            for p in found
        ],
    }


@mcp.tool()
def load_patch(name: str = "", path: str = "", user: bool = False) -> dict[str, object]:
    """Load a patch in Surge XT by name (searched in the library) or by path.
    Relative paths with user=True resolve inside the user patch folder. Loads
    always use absolute paths: Surge XT's load_user can glue the name onto
    the folder on some systems. Requires Surge XT with OSC In enabled."""
    osc = client()
    if path.strip():
        target = path.strip()
        if user and not Path(target).is_absolute():
            user_dir = patches.user_patches_dir()
            if user_dir is not None:
                target = str(user_dir / target)
        osc.send("/patch/load", target.removesuffix(".fxp"))
        return {"loaded": True, "via": "load", "patch": target}
    found = patches.find_patch(name)
    if found is None:
        return {"loaded": False, "error": f"No patch matching {name!r}. Try list_patches."}
    osc.send("/patch/load", found.load_path)
    return {
        "loaded": True,
        "name": found.name,
        "category": found.category,
        "source": found.source,
        "path": found.path,
    }


@mcp.tool()
def save_patch(name: str, user: bool = True) -> dict[str, object]:
    """Save the current sound as a patch and verify the .fxp file lands on
    disk. user=True writes into the Surge XT user patch folder. Absolute
    paths are used because Surge XT's save_user can glue the file name onto
    the folder path on some systems."""
    clean = name.strip().removesuffix(".fxp")
    if not clean:
        return {"saved": False, "error": "Patch name must not be empty."}
    if user:
        user_dir = patches.user_patches_dir()
        if user_dir is None:
            return {"saved": False, "error": "Could not locate the Surge XT user patch folder."}
        target = user_dir / f"{clean}.fxp"
        send_arg = str(target.with_suffix(""))
    else:
        target = Path(f"{clean}.fxp")
        send_arg = clean
    client().send("/patch/save", send_arg)
    # Surge saves asynchronously on its message thread; poll for the file.
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    while time.monotonic() < deadline:
        if target.exists():
            return {"saved": True, "verified": True, "name": clean, "path": str(target)}
        time.sleep(0.1)
    return {
        "saved": False,
        "verified": False,
        "name": clean,
        "error": f"Surge XT did not write {target} within {_VERIFY_DEADLINE_S:.1f}s.",
    }


@mcp.tool()
def random_patch() -> dict[str, object]:
    """Load a random patch in Surge XT (great for inspiration)."""
    client().send("/patch/random")
    time.sleep(0.3)
    result = client().ping()
    return {"loaded": True, "current_patch": result.first_string()}


@mcp.tool()
def next_patch(previous: bool = False) -> dict[str, object]:
    """Step to the next (or previous) patch in the current category."""
    client().send("/patch/decr" if previous else "/patch/incr")
    time.sleep(0.3)
    result = client().ping()
    return {"current_patch": result.first_string()}


@mcp.tool()
def list_parameters(section: str = "", search: str = "") -> dict[str, object]:
    """List curated sound-design parameters by section (oscillator, mixer,
    filter, envelope, lfo, amp, scene, global, macro) or search words. For the
    full live catalog of several hundred parameters, Surge XT must be running."""
    found = catalog.search_catalog(query=search, section=section)
    return {
        "count": len(found),
        "sections": list(catalog.SECTIONS),
        "parameters": [
            {
                "key": s.key,
                "address": s.address,
                "section": s.section,
                "description": s.description,
                "kind": s.kind,
                "min": s.minimum,
                "max": s.maximum,
                "choices": list(s.choices),
            }
            for s in found
        ],
        "note": (
            "float = normalized 0.0-1.0; int = raw value in [min, max]; "
            "bool = 0/1. Use get_parameter for live display values."
        ),
    }


def _doc_info(result: QueryResult) -> dict[str, object] | None:
    """Extract (name, kind, min, max) from /doc replies, if present."""
    for reply in result.replies:
        if reply.address.startswith("/doc") and len(reply.args) >= 4:
            name = str(reply.args[0])
            kind = str(reply.args[1])
            try:
                minimum = float(str(reply.args[2]))
                maximum = float(str(reply.args[3]))
            except (TypeError, ValueError):
                minimum, maximum = 0.0, 1.0
            return {"name": name, "kind": kind, "min": minimum, "max": maximum}
    return None


def _coerce_value(kind: str, minimum: float, maximum: float, value: float) -> float | None:
    """Validate a value against a wire kind. Returns the wire value or None."""
    if kind == "float":
        return float(value) if 0.0 <= value <= 1.0 else None
    if kind == "bool":
        return float(int(value)) if value in (0.0, 1.0, 0, 1) else None
    if kind == "int":
        if float(value).is_integer() and minimum <= value <= maximum:
            return float(int(value))
        return None
    return None


def _kind_error(address: str, kind: str, minimum: float, maximum: float) -> str:
    if kind == "float":
        return f"Value for {address} must be normalized 0.0-1.0."
    if kind == "bool":
        return f"Value for {address} must be 0 or 1."
    return f"Value for {address} must be a whole number {minimum:g}-{maximum:g}."


def _display_of(result: QueryResult) -> str | None:
    """Display string (real units) from a query result's value message."""
    for reply in result.replies:
        if reply.address.startswith("/doc"):
            continue
        for arg in reply.args:
            if isinstance(arg, str) and arg:
                return arg
    return None


_VERIFY_DEADLINE_S = 2.5
_VERIFY_QUERY_TIMEOUT_S = 0.8
_FLOAT_TOLERANCE = 0.01


def _verify(address: str, expected: float, kind: str) -> tuple[bool, float | None, str | None]:
    """Poll Surge XT until it confirms the value (it applies sets async).

    Returns (verified, observed_value, display). Observed/display carry the
    last seen state so callers can report honestly when confirmation fails.
    """
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    observed: float | None = None
    display: str | None = None
    while True:
        result = client().query(address, timeout=_VERIFY_QUERY_TIMEOUT_S)
        value = result.first_float()
        if value is not None:
            observed = value
            display = _display_of(result) or display
            if kind == "float":
                matched = abs(value - expected) <= _FLOAT_TOLERANCE
            else:
                matched = round(value) == round(expected)
            if matched:
                return True, observed, display
        if time.monotonic() >= deadline:
            return False, observed, display
        time.sleep(0.05)


@mcp.tool()
def get_parameter(parameter: str, scene: str = "a", osc: int = 1) -> dict[str, object]:
    """Read a parameter's live value, wire kind, and Surge XT display string.
    Accepts a friendly key (filter1_cutoff, osc_pitch) or a raw /param/... address."""
    address = catalog.resolve_address(parameter, scene=scene, osc=osc)
    if address is None:
        return {"ok": False, "error": f"Unknown parameter {parameter!r}. See list_parameters."}
    result = client().query(address)
    if not result.ok:
        return {"ok": False, "address": address, "error": result.error_text or _osc_error_hint()}
    display = _display_of(result)
    info = _doc_info(result) or {}
    return {
        "ok": True,
        "address": address,
        "value": result.first_float(),
        "display": display or result.first_string(),
        "doc": info,
    }


@mcp.tool()
def set_parameter(
    parameter: str, value: float, scene: str = "a", osc: int = 1
) -> dict[str, object]:
    """Set any parameter. Floats take normalized 0.0-1.0, ints take raw values
    (e.g. oscillator type 0-11), bools take 0/1. Accepts a friendly key or a
    raw /param/... OSC address (Surge XT is queried for its kind first)."""
    address = catalog.resolve_address(parameter, scene=scene, osc=osc)
    if address is None:
        return {"ok": False, "error": f"Unknown parameter {parameter!r}. See list_parameters."}
    spec = catalog.spec_for_address(address, scene=scene, osc=osc)
    kind, minimum, maximum = "float", 0.0, 1.0
    if spec is not None:
        kind, minimum, maximum = spec.kind, spec.minimum, spec.maximum
    else:
        probe = client().query(address)
        if probe.error_text is not None:
            return {"ok": False, "address": address, "error": probe.error_text}
        doc = _doc_info(probe)
        if doc is not None:
            kind = str(doc["kind"])
            minimum = float(str(doc["min"]))
            maximum = float(str(doc["max"]))
    wire = _coerce_value(kind, minimum, maximum, value)
    if wire is None:
        return {"ok": False, "error": _kind_error(address, kind, minimum, maximum)}
    client().send(address, wire)
    verified, observed, display = _verify(address, wire, kind)
    if not verified:
        return {
            "ok": False,
            "address": address,
            "value": wire,
            "kind": kind,
            "verified": False,
            "observed": observed,
            "display": display,
            "error": (
                "Sent, but Surge XT did not confirm the new value within "
                f"{_VERIFY_DEADLINE_S:.1f}s (last seen: {display or observed}). "
                "Is Surge XT running with OSC In/Out enabled? Retry or check surge_doctor."
            ),
        }
    return {
        "ok": True,
        "address": address,
        "value": wire,
        "kind": kind,
        "verified": True,
        "observed": observed,
        "display": display,
    }


@mcp.tool()
def design_sound(description: str, scene: str = "a") -> dict[str, object]:
    """Turn a plain-English sound description ("dark punchy bass", "wide evolving
    pad") into an inspectable parameter recipe. Does not change the synth until
    apply_recipe is called. Works offline."""
    recipe = recipes.design_sound(description, scene=scene)
    return {
        "title": recipe.title,
        "start_category": recipe.start_category,
        "audition": recipe.audition,
        "notes": recipe.notes,
        "steps": [
            {"address": s.address, "value": s.value, "reason": s.reason} for s in recipe.steps
        ],
    }


@mcp.tool()
def apply_recipe(steps: list[dict[str, object]]) -> dict[str, object]:
    """Apply recipe steps from design_sound: each item needs address and value
    (floats 0.0-1.0, ints raw, bools 0/1). Validates every step, then sends
    every move over OSC in order."""
    validated: list[tuple[str, float, str]] = []
    for step in steps:
        address = str(step.get("address", ""))
        try:
            value = float(step.get("value", 0.0))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return {"ok": False, "error": f"Bad value in step {step!r}."}
        if not address.startswith("/param/"):
            return {"ok": False, "error": f"Step needs a /param/... address: {step!r}."}
        spec = catalog.spec_for_address(address)
        kind, minimum, maximum = "float", 0.0, 1.0
        if spec is not None:
            kind, minimum, maximum = spec.kind, spec.minimum, spec.maximum
        wire = _coerce_value(kind, minimum, maximum, value)
        if wire is None:
            return {"ok": False, "error": _kind_error(address, kind, minimum, maximum)}
        validated.append((address, wire, kind))
    applied = []
    for address, wire, _kind in validated:
        client().send(address, wire)
        applied.append({"address": address, "value": wire})
    # Verify the final value of each distinct address (Surge applies async).
    time.sleep(0.25)
    final: dict[str, tuple[float, str]] = {}
    for address, wire, kind in validated:
        final[address] = (wire, kind)
    failures: list[dict[str, object]] = []
    verified_count = 0
    for address, (wire, kind) in final.items():
        verified, observed, _display = _verify(address, wire, kind)
        if verified:
            verified_count += 1
        else:
            failures.append({"address": address, "expected": wire, "observed": observed})
    return {
        "ok": not failures,
        "applied": applied,
        "verified": verified_count,
        "expected": len(final),
        "failures": failures,
        "tip": "Audition with play_chord, then save_patch if it sounds right.",
    }


def _batch(moves: dict[str, float]) -> dict[str, object]:
    applied = []
    for address, value in moves.items():
        if not 0.0 <= value <= 1.0:
            return {"ok": False, "error": f"Value for {address} must be 0.0-1.0."}
        client().send(address, float(value))
        applied.append({"address": address, "value": value})
    verified_count = 0
    failures: list[dict[str, object]] = []
    for address, value in moves.items():
        verified, observed, _display = _verify(address, value, "float")
        if verified:
            verified_count += 1
        else:
            failures.append({"address": address, "expected": value, "observed": observed})
    return {
        "ok": not failures,
        "applied": applied,
        "verified": verified_count,
        "expected": len(moves),
        "failures": failures,
    }


@mcp.tool()
def set_filter(
    cutoff: float = -1.0, resonance: float = -1.0, scene_filter: int = 1, scene: str = "a"
) -> dict[str, object]:
    """Shape the filter. cutoff/resonance are normalized 0.0-1.0; -1 leaves a
    control untouched. Lower cutoff = darker, higher resonance = more whistle."""
    moves: dict[str, float] = {}
    unit = 1 if scene_filter not in (1, 2) else scene_filter
    prefix = f"/param/{scene.lower() if scene.lower() in {'a', 'b'} else 'a'}/filter/{unit}"
    if cutoff >= 0:
        moves[f"{prefix}/cutoff"] = cutoff
    if resonance >= 0:
        moves[f"{prefix}/resonance"] = resonance
    if not moves:
        return {"ok": False, "error": "Set cutoff and/or resonance (0.0-1.0)."}
    return _batch(moves)


@mcp.tool()
def set_envelope(
    section: str = "amp",
    attack: float = -1.0,
    decay: float = -1.0,
    sustain: float = -1.0,
    release: float = -1.0,
    scene: str = "a",
) -> dict[str, object]:
    """Shape an ADSR envelope. section is amp or filter; each stage is 0.0-1.0,
    -1 leaves it untouched. Slow attack + long release = pad; fast decay +
    low sustain = pluck."""
    clean_scene = scene.lower() if scene.lower() in {"a", "b"} else "a"
    eg = "feg" if section.strip().lower() == "filter" else "aeg"
    prefix = f"/param/{clean_scene}/{eg}"
    moves: dict[str, float] = {}
    for stage, value in (
        ("attack", attack),
        ("decay", decay),
        ("sustain", sustain),
        ("release", release),
    ):
        if value >= 0:
            moves[f"{prefix}/{stage}"] = value
    if not moves:
        return {"ok": False, "error": "Set at least one stage (0.0-1.0)."}
    return _batch(moves)


MOD_SOURCES: tuple[str, ...] = (
    "vel",
    "keytrk",
    "pat",
    "at",
    "pb",
    "mw",
    "macro_1",
    "macro_2",
    "macro_3",
    "macro_4",
    "macro_5",
    "macro_6",
    "macro_7",
    "macro_8",
    "aeg",
    "feg",
    "vlfo_1",
    "vlfo_2",
    "vlfo_3",
    "vlfo_4",
    "vlfo_5",
    "vlfo_6",
    "slfo_1",
    "slfo_2",
    "slfo_3",
    "slfo_4",
    "slfo_5",
    "slfo_6",
    "timbre",
    "rel_vel",
    "rand_bi",
    "rand_uni",
    "alt_bi",
    "alt_uni",
    "breath",
    "expr",
    "sus",
    "lowest_key",
    "highest_key",
    "latest_key",
)

# Sources with a separate instance per scene need the a/ or b/ prefix.
_PER_SCENE_SOURCES = (
    {"aeg", "feg", "lowest_key", "highest_key", "latest_key"}
    | {f"vlfo_{n}" for n in range(1, 7)}
    | {f"slfo_{n}" for n in range(1, 7)}
)


@mcp.tool()
def set_modulation(
    source: str, target: str, depth: float, scene: str = "a", index: int = 0, mute: bool = False
) -> dict[str, object]:
    """Route a modulation source (vlfo_1, slfo_2, aeg, feg, vel, keytrk, at,
    pb, mw, macro_1-8, timbre, breath, ...) onto a parameter with depth
    -1.0 to 1.0. target accepts friendly keys or raw /param/... addresses.
    mute=True mutes the routing instead."""
    clean_source = source.strip().lower()
    if clean_source not in MOD_SOURCES:
        return {
            "ok": False,
            "error": f"Unknown source {source!r}. Known: {', '.join(MOD_SOURCES)}.",
        }
    address = catalog.resolve_address(target, scene=scene)
    if address is None:
        return {"ok": False, "error": f"Unknown target {target!r}."}
    if not -1.0 <= depth <= 1.0:
        return {"ok": False, "error": "Depth must be -1.0 to 1.0."}
    clean_scene = scene.lower() if scene.lower() in {"a", "b"} else "a"
    scene_part = f"{clean_scene}/" if clean_source in _PER_SCENE_SOURCES else ""
    mute_part = "mute/" if mute else ""
    index_part = f"/{index}" if index else ""
    osc_address = f"/mod/{mute_part}{scene_part}{clean_source}{index_part}"
    client().send(osc_address, address, float(depth))
    return {"ok": True, "address": osc_address, "target": address, "depth": depth}


@mcp.tool()
def cycle_wavetable(scene: str = "a", osc: int = 1, direction: str = "next") -> dict[str, object]:
    """Step the wavetable of one oscillator (requires a Wavetable oscillator)."""
    scene_clean = scene.lower() if scene.lower() in {"a", "b"} else "a"
    osc_clean = osc if 1 <= osc <= 3 else 1
    step = "decr" if direction.strip().lower() in {"prev", "previous", "decr"} else "incr"
    address = f"/wavetable/{scene_clean}/osc/{osc_clean}/{step}"
    client().send(address)
    result = client().query(f"/wavetable/{scene_clean}/osc/{osc_clean}")
    return {"ok": True, "address": address, "wavetable": result.first_string()}


def _midi(note: str) -> int:
    return recipes.note_name_to_midi(note)


@mcp.tool()
def play_note(note: str = "C3", velocity: int = 100, seconds: float = 1.0) -> dict[str, object]:
    """Play one note (C3, F#2, Bb4, or MIDI number) for a duration and release it."""
    try:
        midi = _midi(note)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    hold = min(max(seconds, 0.05), 30.0)
    vel = min(max(velocity, 1), 127)
    osc = client()
    osc.send("/mnote", float(midi), float(vel))
    time.sleep(hold)
    osc.send("/mnote/rel", float(midi), float(0))
    return {"ok": True, "note": note, "midi": midi, "seconds": hold}


@mcp.tool()
def play_chord(notes: list[str], velocity: int = 90, seconds: float = 2.0) -> dict[str, object]:
    """Play a chord such as ["C3", "Eb3", "G3"] for a duration. Best audition tool."""
    if not notes:
        return {"ok": False, "error": "Provide at least one note."}
    try:
        midis = [_midi(n) for n in notes]
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    hold = min(max(seconds, 0.05), 30.0)
    vel = min(max(velocity, 1), 127)
    osc = client()
    for midi in midis:
        osc.send("/mnote", float(midi), float(vel))
    time.sleep(hold)
    for midi in midis:
        osc.send("/mnote/rel", float(midi), float(0))
    return {"ok": True, "notes": notes, "midi": midis, "seconds": hold}


@mcp.tool()
def play_melody(
    notes: list[str], note_seconds: float = 0.4, velocity: int = 95
) -> dict[str, object]:
    """Play a short monophonic melody (note names in order). Total time is capped."""
    if not notes:
        return {"ok": False, "error": "Provide at least one note."}
    if len(notes) * note_seconds > 30.0:
        return {"ok": False, "error": "Melody too long; keep total under 30 seconds."}
    try:
        midis = [_midi(n) for n in notes]
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    vel = min(max(velocity, 1), 127)
    step = min(max(note_seconds, 0.05), 4.0)
    osc = client()
    for midi in midis:
        osc.send("/mnote", float(midi), float(vel))
        time.sleep(step)
        osc.send("/mnote/rel", float(midi), float(0))
    return {"ok": True, "notes": notes, "midi": midis}


@mcp.tool()
def stop_notes() -> dict[str, object]:
    """Silence all sounding notes (all-notes-off)."""
    client().send("/allnotesoff")
    return {"ok": True}


@mcp.tool()
def set_macro(number: int, value: float) -> dict[str, object]:
    """Move performance macro 1-8 to a normalized value 0.0-1.0. Macros are
    smoothed by Surge XT, so the result is verified by polling readback."""
    if not 1 <= number <= 8:
        return {"ok": False, "error": "Macro number must be 1-8."}
    if not 0.0 <= value <= 1.0:
        return {"ok": False, "error": "Value must be 0.0-1.0."}
    address = f"/param/macro/{number}"
    client().send(address, float(value))
    verified, observed, display = _verify(address, float(value), "float")
    if not verified:
        return {
            "ok": False,
            "macro": number,
            "value": value,
            "verified": False,
            "observed": observed,
            "display": display,
            "error": "Sent, but Surge XT did not confirm the macro value in time.",
        }
    return {
        "ok": True,
        "macro": number,
        "value": value,
        "verified": True,
        "observed": observed,
        "display": display,
    }


@mcp.tool()
def render_preview(
    notes: list[str],
    seconds: float = 2.0,
    velocity: int = 100,
    patch_path: str = "",
    output_path: str = "preview.wav",
) -> dict[str, object]:
    """Render notes to a WAV file headlessly. Requires the optional surgepy
    bindings; without them this reports exactly how to enable rendering."""
    try:
        midis = [_midi(n) for n in notes] if notes else [48]
    except ValueError as exc:
        return {"rendered": False, "reason": str(exc)}
    return render.render_notes(
        midis,
        seconds=min(max(seconds, 0.1), 30.0),
        velocity=velocity,
        patch_path=patch_path,
        output_path=output_path,
    )


@mcp.resource("surge://guide")
def guide_resource() -> str:
    """Setup and sound-design guide for Surge XT over MCP."""
    return (
        "# Surge XT MCP guide\n\n"
        "1. Install Surge XT 1.3+ and open it (standalone or DAW plugin).\n"
        "2. Menu -> OSC Settings: enable OSC In (53280) and OSC Out (127.0.0.1:53281).\n"
        "3. Call surge_status, then design_sound -> apply_recipe -> play_chord.\n"
        "4. Refine with set_filter / set_envelope / set_parameter, then save_patch.\n\n"
        "All parameter values are normalized 0.0-1.0. Use get_parameter to see "
        "Surge XT's display values in real units. Offline tools (patch browsing, "
        "recipes, catalog) work without Surge XT running."
    )


@mcp.resource("surge://parameters")
def parameters_resource() -> str:
    """Curated parameter catalog as text."""
    lines = ["# Surge XT curated parameters (normalized 0.0-1.0)", ""]
    for spec in catalog.CATALOG:
        lines.append(f"- {spec.key} -> {spec.address} [{spec.section}] {spec.description}")
    return "\n".join(lines)


@mcp.prompt()
def design_a_sound(description: str) -> str:
    """Guided sound-design session for a described sound."""
    return (
        f"Design this sound in Surge XT: {description}\n\n"
        "Steps: 1) surge_status to confirm the connection. "
        "2) design_sound with the description and review the recipe with me. "
        "3) Load a starting patch from the suggested category if I approve. "
        "4) apply_recipe, then play_chord to audition. "
        "5) Refine brightness with set_filter and shape with set_envelope. "
        "6) Offer to save_patch with a descriptive name. "
        "Explain each sonic choice in one short sentence as you go."
    )


@mcp.prompt()
def explain_current_patch() -> str:
    """Explain what the currently loaded patch is doing."""
    return (
        "Explain the current Surge XT patch. First call surge_status for the patch "
        "name, then get_parameter on the oscillator types/levels, filter cutoff and "
        "resonance, both envelopes, and any macros. Summarize the synthesis recipe "
        "(oscillators -> filter -> envelopes -> character) in plain language, then "
        "suggest three one-move variations (darker, wider, punchier) using set_parameter."
    )


def main() -> None:
    """Console entry point: stdio by default, HTTP when MCP_TRANSPORT=http."""
    if _config.transport == "http":
        mcp.settings.host = _config.http_host
        mcp.settings.port = _config.http_port
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
