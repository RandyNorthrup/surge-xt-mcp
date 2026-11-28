"""Surge XT MCP server.

Run over stdio (default, for Claude Desktop, Cursor, and Claude Code) or
Streamable HTTP (``MCP_TRANSPORT=http``). Live tools talk OSC to a running
Surge XT 1.3+ instance; patch-library and recipe tools also work offline.
"""

from __future__ import annotations

import time

from mcp.server.fastmcp import FastMCP

from surge_xt_mcp import catalog, patches, recipes, render
from surge_xt_mcp.config import ServerConfig
from surge_xt_mcp.osc_client import SurgeOscClient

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
    """Load a patch in Surge XT by name (searched in the library) or absolute
    .fxp path. With user=True, the name/path is resolved inside the user patch
    folder. Requires Surge XT running with OSC In enabled."""
    osc = client()
    if path.strip():
        target = path.strip()
        if user:
            osc.send("/patch/load_user", target.removesuffix(".fxp"))
            return {"loaded": True, "via": "load_user", "patch": target}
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
    """Save the current sound as a patch. user=True writes into Documents/Surge XT/Patches."""
    clean = name.strip().removesuffix(".fxp")
    if not clean:
        return {"saved": False, "error": "Patch name must not be empty."}
    client().send("/patch/save_user" if user else "/patch/save", clean)
    return {"saved": True, "name": clean, "user": user}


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
    """List curated sound-design parameters by section (oscillator, filter,
    envelope, lfo, global, macro) or search words. For the full live catalog
    of several hundred parameters, Surge XT must be running."""
    found = catalog.search_catalog(query=search, section=section)
    return {
        "count": len(found),
        "sections": list(catalog.SECTIONS),
        "parameters": [
            {"key": s.key, "address": s.address, "section": s.section, "description": s.description}
            for s in found
        ],
        "note": "Values are normalized 0.0-1.0. Use get_parameter for live display values.",
    }


@mcp.tool()
def get_parameter(parameter: str, scene: str = "a", osc: int = 1) -> dict[str, object]:
    """Read a parameter's live normalized value and Surge XT display string.
    Accepts a friendly key (filter1_cutoff, osc_pitch) or a raw /param/... address."""
    address = catalog.resolve_address(parameter, scene=scene, osc=osc)
    if address is None:
        return {"ok": False, "error": f"Unknown parameter {parameter!r}. See list_parameters."}
    result = client().query(address)
    if not result.ok:
        return {"ok": False, "address": address, "error": result.error_text or _osc_error_hint()}
    display = None
    for reply in result.replies:
        for arg in reply.args:
            if isinstance(arg, str) and arg and "%" not in arg:
                display = arg
    return {
        "ok": True,
        "address": address,
        "value": result.first_float(),
        "display": display or result.first_string(),
        "replies": [
            {"address": r.address, "args": [str(a) for a in r.args]} for r in result.replies
        ],
    }


@mcp.tool()
def set_parameter(
    parameter: str, value: float, scene: str = "a", osc: int = 1
) -> dict[str, object]:
    """Set any parameter to a normalized value 0.0-1.0. Accepts a friendly key
    or a raw /param/... OSC address (escape hatch for the full parameter set)."""
    address = catalog.resolve_address(parameter, scene=scene, osc=osc)
    if address is None:
        return {"ok": False, "error": f"Unknown parameter {parameter!r}. See list_parameters."}
    if not 0.0 <= value <= 1.0:
        return {"ok": False, "error": "Value must be normalized 0.0-1.0."}
    client().send(address, float(value))
    return {
        "ok": True,
        "address": address,
        "value": value,
        "tip": "Call get_parameter to read back Surge XT's display value.",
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
    (0.0-1.0). Sends every move over OSC in order."""
    applied: list[dict[str, object]] = []
    for step in steps:
        address = str(step.get("address", ""))
        try:
            value = float(step.get("value", 0.0))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return {"ok": False, "error": f"Bad value in step {step!r}."}
        if not address.startswith("/param/") or not 0.0 <= value <= 1.0:
            return {
                "ok": False,
                "error": f"Step needs a /param/... address and value 0.0-1.0: {step!r}.",
            }
        client().send(address, value)
        applied.append({"address": address, "value": value})
    return {
        "ok": True,
        "applied": applied,
        "tip": "Audition with play_chord, then save_patch if it sounds right.",
    }


def _batch(moves: dict[str, float]) -> dict[str, object]:
    applied = []
    for address, value in moves.items():
        if not 0.0 <= value <= 1.0:
            return {"ok": False, "error": f"Value for {address} must be 0.0-1.0."}
        client().send(address, float(value))
        applied.append({"address": address, "value": value})
    return {"ok": True, "applied": applied}


@mcp.tool()
def set_filter(
    cutoff: float = -1.0, resonance: float = -1.0, scene_filter: int = 1
) -> dict[str, object]:
    """Shape the filter. cutoff/resonance are normalized 0.0-1.0; -1 leaves a
    control untouched. Lower cutoff = darker, higher resonance = more whistle."""
    moves: dict[str, float] = {}
    prefix = f"/param/filter_{1 if scene_filter not in (1, 2) else scene_filter}"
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
) -> dict[str, object]:
    """Shape an ADSR envelope. section is amp or filter; each stage is 0.0-1.0,
    -1 leaves it untouched. Slow attack + long release = pad; fast decay +
    low sustain = pluck."""
    prefix = "/param/filter_eg" if section.strip().lower() == "filter" else "/param/amp_eg"
    moves: dict[str, float] = {}
    for stage, value in (("a", attack), ("d", decay), ("s", sustain), ("r", release)):
        if value >= 0:
            moves[f"{prefix}/{stage}"] = value
    if not moves:
        return {"ok": False, "error": "Set at least one stage (0.0-1.0)."}
    return _batch(moves)


@mcp.tool()
def set_modulation(
    source: str, target: str, depth: float, scene: str = "a", index: int = 0, mute: bool = False
) -> dict[str, object]:
    """Route a modulation source (lfo_1, amp_eg, velocity, macro_1...) onto a
    parameter with normalized depth. target accepts friendly keys or raw
    /param/... addresses. mute=True mutes the routing instead."""
    address = catalog.resolve_address(target, scene=scene)
    if address is None:
        return {"ok": False, "error": f"Unknown target {target!r}."}
    if not -1.0 <= depth <= 1.0:
        return {"ok": False, "error": "Depth must be -1.0 to 1.0."}
    scene_part = f"{scene.lower()}/" if scene.lower() in {"a", "b"} else ""
    mute_part = "mute/" if mute else ""
    index_part = f"/{index}" if index else ""
    osc_address = f"/mod/{mute_part}{scene_part}{source.strip()}{index_part}"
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
    """Move performance macro 1-8 to a normalized value 0.0-1.0."""
    if not 1 <= number <= 8:
        return {"ok": False, "error": "Macro number must be 1-8."}
    if not 0.0 <= value <= 1.0:
        return {"ok": False, "error": "Value must be 0.0-1.0."}
    client().send(f"/param/macro/{number}", float(value))
    return {"ok": True, "macro": number, "value": value}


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
