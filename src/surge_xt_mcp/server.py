"""Surge XT MCP server.

Run over stdio (default, for Claude Desktop, Cursor, and Claude Code) or
Streamable HTTP (``MCP_TRANSPORT=http``). Live tools talk OSC to a running
Surge XT instance with the 1.3.4 OSC protocol; patch-library and recipe tools also work offline.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import replace
from functools import wraps
from pathlib import Path
from typing import ParamSpec

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from surge_xt_mcp import catalog, patches, recipes, render
from surge_xt_mcp.config import ServerConfig
from surge_xt_mcp.osc_client import QueryResult, SurgeOscClient

INSTRUCTIONS = """You control Surge XT, a free open-source hybrid synthesizer, over OSC.

Workflow: call surge_status first. If Surge XT is unreachable, tell the user to open
Surge XT (standalone or in their DAW), enable OSC In and OSC Out under Menu -> OSC
Settings, and keep the default ports (in 53280, out 53281) unless configured otherwise.
Use design_sound to turn plain-English requests ("dark reese bass", "wide evolving pad")
into inspectable parameter recipes, apply them, then audition with play_note/play_chord.
Float parameters use normalized values. Integers take raw values. get_parameter returns Surge XT's
display string (Hz, seconds, percent) so you can reason in real units.
Patch tools browse the installed factory, third-party and user libraries.
Offline WAV rendering (render_preview) works only when the optional surgepy bindings
are installed; without them, audition live instead and say so plainly."""

_config = ServerConfig.from_env()
_client: SurgeOscClient | None = None

_client_lock = threading.Lock()
_edit_lock = threading.RLock()
_cancelled: ContextVar[threading.Event | None] = ContextVar("cancelled", default=None)
_P = ParamSpec("_P")


def _http_security(config: ServerConfig) -> TransportSecuritySettings:
    hosts = {"localhost", "127.0.0.1", "[::1]"}
    for host in (config.http_host, config.http_public_host):
        if host and host not in ("0.0.0.0", "::", "*"):
            hosts.add(f"[{host}]" if ":" in host and not host.startswith("[") else host.lower())
    authorities = sorted({entry for host in hosts for entry in (host, f"{host}:*")})
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=authorities,
        allowed_origins=[
            f"{scheme}://{host}" for scheme in ("http", "https") for host in authorities
        ],
    )


mcp = FastMCP(
    "surge-xt",
    instructions=INSTRUCTIONS,
    host=_config.http_host,
    port=_config.http_port,
    transport_security=_http_security(_config),
)


def tool(fn: Callable[_P, dict[str, object]]) -> Callable[_P, dict[str, object]]:
    """Keep blocking OSC and filesystem calls off the MCP event loop."""

    @wraps(fn)
    async def invoke(*args: _P.args, **kwargs: _P.kwargs) -> dict[str, object]:
        cancelled = threading.Event()
        token = _cancelled.set(cancelled)
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": f"{exc}. Check the supplied path or surge_doctor."}

        finally:
            _cancelled.reset(token)

    mcp.add_tool(invoke)
    return fn


def edit(fn: Callable[_P, dict[str, object]]) -> Callable[_P, dict[str, object]]:
    """Keep each synth edit and its readback together across MCP sessions."""

    @wraps(fn)
    def invoke(*args: _P.args, **kwargs: _P.kwargs) -> dict[str, object]:
        with _edit_lock:
            cancelled = _cancelled.get()
            if cancelled is not None and cancelled.is_set():
                return {"ok": False, "error": "Edit cancelled before dispatch."}
            return fn(*args, **kwargs)

    return invoke


def client() -> SurgeOscClient:
    global _client
    with _client_lock:
        if _client is None:
            _client = SurgeOscClient(_config)
        return _client


def _osc_error_hint() -> str:
    return (
        "No reply from Surge XT. Open Surge XT 1.3.4, enable OSC In and OSC Out "
        "(Menu -> OSC Settings), and confirm Surge XT OSC In matches "
        f"SURGE_OSC_SEND_PORT ({_config.osc_send_port}) and OSC Out matches "
        f"SURGE_OSC_RECV_PORT ({_config.osc_recv_port})."
    )


@tool
def surge_status() -> dict[str, object]:
    """Report server config, OSC reachability, current patch, and render availability."""
    result = client().ping()
    connected = result.ok and result.first_string() is not None
    hint = None if connected else result.error_text or _osc_error_hint()
    if result.error_text == "No query available for 'patch'":
        hint = (
            "The synth replied but lacks the required patch readback. "
            "Use Surge XT 1.3.4 for the verified live workflow. Offline tools are available."
        )
    return {
        "ok": connected,
        "connected": connected,
        "osc_listen_host": _config.osc_listen_host,
        "osc_host": _config.osc_host,
        "osc_send_port": _config.osc_send_port,
        "osc_recv_port": _config.osc_recv_port,
        "listen_error": client().listen_error,
        "current_patch": result.first_string() if connected else None,
        "hint": hint,
        "render": render.render_status(),
        "transport": _config.transport,
    }


@tool
def surge_doctor() -> dict[str, object]:
    """Diagnose installation: patch roots found, patch counts, OSC settings, and fixes."""
    roots = []
    for root in patches.default_patch_roots():
        exists = root.path.is_dir()
        count = sum(1 for _ in patches.iter_patches(root)) if exists else 0
        roots.append(
            {"source": root.source, "path": str(root.path), "exists": exists, "patches": count}
        )
    status = surge_status()
    return {
        "surge_found": any(bool(r["exists"]) for r in roots),
        "roots": roots,
        "osc": status,
        "setup_steps": [
            "Install Surge XT 1.3.4 from https://surge-synthesizer.github.io/",
            "Open Surge XT standalone or as a plugin in your DAW.",
            f"Use OSC In {_config.osc_send_port} and OSC Out {_config.osc_recv_port}.",
            "Keep Surge XT open while using live tools; patch browsing works without it.",
        ],
    }


@tool
def list_patch_categories(source: str = "") -> dict[str, object]:
    """List patch categories (Basses, Pads, Leads...) with counts. Works offline."""
    return {"categories": patches.list_categories(source=source)}


@tool
def list_patches(
    category: str = "", search: str = "", source: str = "", limit: int = 50, offset: int = 0
) -> dict[str, object]:
    """Browse installed patches. Filters: category, substring search, source
    (factory/thirdparty/user). Works offline; use load_patch to audition one."""
    if not 1 <= limit <= 500 or offset < 0:
        return {"ok": False, "error": "Use limit 1-500 and a nonnegative offset."}
    found = patches.scan_patches(
        category=category, search=search, source=source, limit=limit + 1, offset=offset
    )
    return {
        "count": min(limit, len(found)),
        "next_offset": offset + limit if len(found) > limit else None,
        "patches": [
            {"name": p.name, "category": p.category, "source": p.source, "path": p.path}
            for p in found[:limit]
        ],
    }


def _patch_readback(expected: Path | None, previous: str | None = None) -> dict[str, object]:
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    while True:
        result = client().query("/patch", timeout=_VERIFY_QUERY_TIMEOUT_S)
        observed = result.first_string()
        if (
            observed
            and observed != "<unknown patch>"
            and (
                (expected is None and observed != previous)
                or (expected is not None and Path(observed) in (expected, expected.with_suffix("")))
            )
        ):
            return {"ok": True, "verified": True, "loaded": True, "current_patch": observed}
        if result.error_text or time.monotonic() >= deadline:
            return {
                "ok": False,
                "loaded": False,
                "verified": False,
                "current_patch": observed,
                "error": result.error_text or "Patch change unconfirmed. Check surge_status.",
            }
        time.sleep(0.05)


@tool
@edit
def load_patch(name: str = "", path: str = "", user: bool = False) -> dict[str, object]:
    """Load by library name or file path and verify the reported patch path."""
    details: dict[str, object] = {}
    if path.strip():
        try:
            target = patches.patch_path(path, user and not Path(path).is_absolute())
        except ValueError as exc:
            return {"ok": False, "loaded": False, "error": str(exc)}
    else:
        found = patches.find_patch(name)
        if found is None:
            return {
                "ok": False,
                "loaded": False,
                "error": f"No patch matching {name!r}. Try list_patches.",
            }
        target = Path(found.path)
        details.update(name=found.name, source=found.source, category=found.category)
    if _config.osc_host in ("localhost", "127.0.0.1") and not target.is_file():
        return {"ok": False, "loaded": False, "error": f"Patch file does not exist: {target}"}
    client().send("/patch/load", str(target.with_suffix("")))
    return {
        **details,
        "via": "load",
        "patch": str(target),
        "path": str(target),
        **_patch_readback(target),
    }


@tool
@edit
def save_patch(name: str, user: bool = True, overwrite: bool = False) -> dict[str, object]:
    """Save to a fresh FXP. Use overwrite=True to replace an existing destination."""
    try:
        target = patches.patch_path(name, user)
        if target.exists() and not overwrite:
            raise ValueError("Patch already exists. Choose another name or set overwrite=True.")
        if not target.parent.is_dir():
            if user:
                target.parent.mkdir(parents=True, exist_ok=True)
            else:
                raise ValueError("Choose an existing output directory.")
        before = patches.saved_file_state(target)
        client().send("/patch/save", str(target.with_suffix("")))
        deadline = time.monotonic() + _VERIFY_DEADLINE_S
        while time.monotonic() < deadline:
            after = patches.saved_file_state(target)
            if after is not None and before != after:
                return {
                    "ok": True,
                    "saved": True,
                    "verified": True,
                    "name": target.stem,
                    "path": str(target),
                }
            time.sleep(0.05)
    except (ValueError, OSError) as exc:
        return {"ok": False, "saved": False, "verified": False, "error": str(exc)}
    return {
        "ok": False,
        "saved": False,
        "verified": False,
        "path": str(target),
        "error": "No fresh, complete FXP appeared. Check OSC settings and destination permissions.",
    }


def _browse_patch(address: str) -> dict[str, object]:
    previous = client().ping().first_string()
    if previous is None:
        return {"ok": False, "loaded": False, "error": _osc_error_hint()}
    client().send(address)
    return _patch_readback(None, previous)


@tool
@edit
def random_patch() -> dict[str, object]:
    """Load a random patch and check the current patch changed."""
    return _browse_patch("/patch/random")


@tool
@edit
def next_patch(previous: bool = False) -> dict[str, object]:
    """Step to the next or previous patch and verify the change."""
    return _browse_patch("/patch/decr" if previous else "/patch/incr")


@tool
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
        if reply.address == f"/doc{result.address}":
            return catalog.read_doc(reply.args)
    return None


def _options(result: QueryResult) -> dict[str, float]:
    return {
        reply.address.rsplit("/", 1)[1][:-1]: float(reply.args[0])
        for reply in result.replies
        if reply.address.startswith(result.address + "/")
        and reply.address.endswith("+")
        and reply.args
        and isinstance(reply.args[0], (int, float))
    }


@tool
def discover_parameters(
    search: str = "",
    prefix: str = "",
    offset: int = 0,
    limit: int = 50,
    include_disabled: bool = False,
) -> dict[str, object]:
    """Search a fresh live parameter dump by address or name. Page with next_offset.
    Value is the OSC wire value. For floats min/max describe the synth's internal range."""
    if offset < 0 or not 1 <= limit <= 500:
        return {"ok": False, "error": "Use limit 1-500 and a nonnegative offset."}
    result = client().query("/all_params")
    rows = catalog.live_parameters(result)
    if not result.ok or not rows:
        return {"ok": False, "error": result.error_text or _osc_error_hint()}
    needle = search.casefold().strip()
    filtered = [
        r
        for r in rows
        if str(r["address"]).startswith(prefix)
        and (include_disabled or r.get("name") != "Disabled")
        and needle in f"{r['address']} {r.get('name', '')}".casefold()
    ]
    page = filtered[offset : offset + limit]
    return {
        "ok": True,
        "observed": len(rows),
        "total": len(filtered),
        "count": len(page),
        "next_offset": offset + limit if offset + limit < len(filtered) else None,
        "parameters": page,
        "note": "UDP dump reports observed values. Query individual controls for fresh readback.",
    }


@tool
@edit
def capture_parameters(parameters: list[str], scene: str = "a", osc: int = 1) -> dict[str, object]:
    """Capture selected live values as reusable apply_recipe steps for A/B comparisons."""
    if not 1 <= len(parameters) <= 64:
        return {"ok": False, "error": "Select 1-64 parameters."}
    steps = []
    for name in parameters:
        result = get_parameter(name, scene, osc)
        if not result["ok"]:
            return {"ok": False, "parameter": name, "error": result["error"]}
        steps.append(
            {"address": result["address"], "value": result["value"], "display": result["display"]}
        )
    return {"ok": True, "steps": steps}


@tool
def list_effects() -> dict[str, object]:
    """Inspect the live scene, send and global effect slot types."""
    result = client().query("/all_params")
    slots = [
        r
        for r in catalog.live_parameters(result)
        if str(r["address"]).startswith("/param/fx/") and str(r["address"]).endswith("/type")
    ]
    if not slots or not result.ok:
        return {"ok": False, "error": result.error_text or _osc_error_hint()}
    return {
        "ok": True,
        "slots": slots,
        "types": list(catalog.EFFECT_TYPES),
        "count": len(slots),
        "tip": "Search discover_parameters with the slot prefix for its current controls.",
    }


@tool
@edit
def set_effect(
    chain: str, slot: int, effect_type: int | str | None = None, bypass: bool | None = None
) -> dict[str, object]:
    """Set an effect by name or wire ID, or bypass a slot in a, b, send or global."""
    chain = chain.lower()
    if chain not in ("a", "b", "send", "global") or not 1 <= slot <= 4:
        return {"ok": False, "error": "Select a/b/send/global and slot 1-4."}
    if effect_type is None and bypass is None:
        return {"ok": False, "error": "Supply effect_type or bypass."}
    base = f"/param/fx/{chain}/{slot}"
    changes = []
    if isinstance(effect_type, str):
        names = {name.casefold(): idx for idx, name in enumerate(catalog.EFFECT_TYPES)}
        if effect_type.strip().casefold() not in names:
            return {
                "ok": False,
                "error": "Use an effect name from list_effects.types or a numeric ID.",
            }
        effect_type = names[effect_type.strip().casefold()]
    if effect_type is not None:
        change = set_parameter(base + "/type", effect_type)
        if not change["ok"]:
            return change
        changes.append(change)
    if bypass is not None:
        address = base + "/deactivate"
        client().send(address, float(bypass))
        matched, observed, _ = _verify(address, float(bypass), "bool")
        changes.append({"address": address, "verified": matched, "observed": observed})
        if not matched:
            return {
                "ok": False,
                "changes": changes,
                "error": "Surge did not confirm the bypass state.",
            }
    return {"ok": True, "changes": changes}


@tool
@edit
def set_parameter_option(
    parameter: str, option: str, value: int, scene: str = "a", osc: int = 1
) -> dict[str, object]:
    """Set a switch advertised in get_parameter.options, or a portamento curve (-1, 0, 1)."""
    address = catalog.resolve_address(parameter, scene=scene, osc=osc)
    if address is None:
        return {"ok": False, "error": "Select a known parameter or a raw /param address."}
    allowed = (-1, 0, 1) if option == "curve" else (0, 1)
    if value not in allowed or option == "deform":
        return {"ok": False, "error": "Choose a supported switch (0/1) or curve (-1/0/1)."}
    before = client().query(address)
    if not before.ok or option not in _options(before):
        return {
            "ok": False,
            "error": before.error_text or "Option unavailable. Check get_parameter.options.",
        }
    client().send(f"{address}/{option}+", float(value))
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    while True:
        current = client().query(address, timeout=_VERIFY_QUERY_TIMEOUT_S)
        observed = _options(current).get(option)
        if current.ok and observed == value:
            return {
                "ok": True,
                "verified": True,
                "address": address,
                "option": option,
                "observed": observed,
            }
        if current.error_text or time.monotonic() >= deadline:
            return {
                "ok": False,
                "verified": False,
                "observed": observed,
                "error": current.error_text or "Option change unconfirmed. Check get_parameter.",
            }


def _coerce_value(kind: str, minimum: float, maximum: float, value: float) -> float | None:
    """Validate a value against a wire kind. Returns the wire value or None."""
    if kind == "float":
        return float(value) if 0.0 <= value <= 1.0 else None
    if kind == "bool":
        return float(value) if value in (0.0, 1.0) else None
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


_VERIFY_DEADLINE_S = 2.5
_VERIFY_QUERY_TIMEOUT_S = 0.8
_FLOAT_TOLERANCE = 0.0001
# Legacy macro smoothing approaches the target asymptotically.
_MACRO_TOLERANCE = 0.001
_BATCH_VERIFY_SECONDS = 15.0


def _verify(
    address: str, expected: float, kind: str, *, batch_deadline: float | None = None
) -> tuple[bool, float | None, str | None]:
    """Poll Surge XT until it confirms the value (it applies sets async).

    Returns (verified, observed_value, display). Observed/display carry the
    last seen state so callers can report honestly when confirmation fails.
    """
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    if batch_deadline is not None:
        deadline = min(deadline, batch_deadline)
    tolerance = _MACRO_TOLERANCE if address.startswith("/param/macro/") else _FLOAT_TOLERANCE
    observed: float | None = None
    display: str | None = None
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False, observed, display
        result = client().query(address, timeout=min(remaining, _VERIFY_QUERY_TIMEOUT_S))
        value = result.first_float()
        if value is not None:
            observed = value
            display = result.first_string() or display
            matched = abs(value - expected) <= tolerance if kind == "float" else value == expected
            if matched:
                return True, observed, display
        if time.monotonic() >= deadline:
            return False, observed, display
        time.sleep(0.05)


@tool
def get_parameter(parameter: str, scene: str = "a", osc: int = 1) -> dict[str, object]:
    """Read a parameter's live value, wire kind, and Surge XT display string.
    Accepts a friendly key (filter1_cutoff, osc_pitch) or a raw /param/... address."""
    address = catalog.resolve_address(parameter, scene=scene, osc=osc)
    if address is None:
        return {"ok": False, "error": f"Unknown parameter {parameter!r}. See list_parameters."}
    result = client().query(address)
    if result.first_float() is None:
        return {"ok": False, "address": address, "error": result.error_text or _osc_error_hint()}
    display = result.first_string()
    info = _doc_info(result) or {}
    return {
        "ok": True,
        "address": address,
        "value": result.first_float(),
        "display": display,
        "doc": info,
        "options": _options(result),
    }


def _wire_bounds(address: str) -> tuple[str, float, float] | str:
    spec = catalog.spec_for_address(address)
    # Generic oscillator controls change type/function with oscillator algorithm.
    if spec is not None and not address.rsplit("/", 1)[1].startswith("param"):
        return spec.kind, spec.minimum, spec.maximum
    probe = client().query(address)
    doc = _doc_info(probe)
    if not probe.ok or doc is None:
        return probe.error_text or f"No parameter metadata for {address}. Use discover_parameters."
    return str(doc["kind"]), float(str(doc["min"])), float(str(doc["max"]))


@tool
@edit
def set_parameter(
    parameter: str, value: float, scene: str = "a", osc: int = 1
) -> dict[str, object]:
    """Set any parameter. Floats take normalized 0.0-1.0, ints take raw values
    (e.g. oscillator type 0-11), bools take 0/1. Accepts a friendly key or a
    raw /param/... OSC address (Surge XT is queried for its kind first)."""
    address = catalog.resolve_address(parameter, scene=scene, osc=osc)
    if address is None:
        return {"ok": False, "error": f"Unknown parameter {parameter!r}. See list_parameters."}
    bounds = _wire_bounds(address)
    if isinstance(bounds, str):
        return {"ok": False, "address": address, "error": bounds}
    kind, minimum, maximum = bounds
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


@tool
def design_sound(description: str, scene: str = "a") -> dict[str, object]:
    """Turn a plain-English sound description ("dark punchy bass", "wide evolving
    pad") into an inspectable parameter recipe. Does not change the synth until
    apply_recipe is called. Works offline."""
    if scene.lower() not in ("a", "b") or not description.strip():
        return {"ok": False, "error": "Describe a sound and select scene a or b."}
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


def _recipe_move(step: dict[str, object]) -> tuple[str, float, str] | str:
    address = str(step.get("address", ""))
    if not address.startswith("/param/") or catalog.resolve_address(address) != address:
        return f"Step needs a concrete /param/... address: {address!r}."
    raw = step.get("value")
    if not isinstance(raw, (int, float, str)):
        return f"Missing numeric value for {address}."
    try:
        value = float(raw)
    except (ValueError, OverflowError):
        return f"Bad value for {address}."
    bounds = _wire_bounds(address)
    if isinstance(bounds, str):
        return bounds
    kind, minimum, maximum = bounds
    wire = _coerce_value(kind, minimum, maximum, value)
    if wire is None:
        return _kind_error(address, kind, minimum, maximum)
    return address, wire, kind


@tool
@edit
def apply_recipe(steps: list[dict[str, object]]) -> dict[str, object]:
    """Apply recipe steps from design_sound: each item needs address and value
    (floats 0.0-1.0, ints raw, bools 0/1). Validates every step, then sends
    every move over OSC in order."""
    validated: list[tuple[str, float, str]] = []
    if not 1 <= len(steps) <= 64:
        return {"ok": False, "error": "Supply 1-64 recipe steps."}
    for step in steps:
        move = _recipe_move(step)
        if isinstance(move, str):
            return {"ok": False, "error": move}
        validated.append(move)
    applied: list[dict[str, object]] = []
    for address, wire, _kind in validated:
        try:
            client().send(address, wire)
        except OSError as exc:
            return {
                "ok": False,
                "applied": applied,
                "verified": 0,
                "error": f"Send failed at {address}: {exc}. Check current values before retrying.",
            }
        applied.append({"address": address, "value": wire})
    # Verify the final value of each distinct address (Surge applies async).
    time.sleep(0.25)
    final: dict[str, tuple[float, str]] = {}
    for address, wire, kind in validated:
        final[address] = (wire, kind)
    failures: list[dict[str, object]] = []
    verified_count = 0
    batch_deadline = time.monotonic() + _BATCH_VERIFY_SECONDS
    for address, (wire, kind) in final.items():
        verified, observed, _display = _verify(address, wire, kind, batch_deadline=batch_deadline)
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
        "error": "Some edits were unconfirmed. Inspect failures with get_parameter."
        if failures
        else None,
        "tip": "Audition with play_chord, then save_patch if it sounds right.",
    }


def _batch(moves: dict[str, float]) -> dict[str, object]:
    return apply_recipe([{"address": a, "value": v} for a, v in moves.items()])


@tool
def set_filter(
    cutoff: float = -1.0, resonance: float = -1.0, scene_filter: int = 1, scene: str = "a"
) -> dict[str, object]:
    """Shape the filter. cutoff/resonance are normalized 0.0-1.0; -1 leaves a
    control untouched. Lower cutoff = darker, higher resonance = more whistle."""
    moves: dict[str, float] = {}
    if scene.lower() not in ("a", "b") or scene_filter not in (1, 2):
        return {"ok": False, "error": "Select scene a/b and filter 1/2."}
    unit = scene_filter
    prefix = f"/param/{scene.lower()}/filter/{unit}"
    if cutoff != -1:
        moves[f"{prefix}/cutoff"] = cutoff
    if resonance != -1:
        moves[f"{prefix}/resonance"] = resonance
    if not moves:
        return {"ok": False, "error": "Set cutoff and/or resonance (0.0-1.0)."}
    return _batch(moves)


@tool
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
    if scene.lower() not in ("a", "b") or section.strip().lower() not in ("amp", "filter"):
        return {"ok": False, "error": "Select scene a/b and envelope amp/filter."}
    clean_scene = scene.lower()
    eg = "feg" if section.strip().lower() == "filter" else "aeg"
    prefix = f"/param/{clean_scene}/{eg}"
    moves: dict[str, float] = {}
    for stage, value in (
        ("attack", attack),
        ("decay", decay),
        ("sustain", sustain),
        ("release", release),
    ):
        if value != -1:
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


@tool
@edit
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
    if not -1.0 <= depth <= 1.0 or index < 0:
        return {"ok": False, "error": "Use depth -1 to 1 and a nonnegative index."}
    scene_part = f"{scene.lower()}/" if clean_source in _PER_SCENE_SOURCES else ""
    index_part = f"/{index}" if index else ""
    route = f"/mod/{'mute/' if mute else ''}{scene_part}{clean_source}{index_part}"
    # In mute mode depth is the requested mute switch; zero unmutes.
    if mute and depth not in (0, 1):
        return {"ok": False, "error": "Muted routes take depth 1 to mute or 0 to unmute."}
    client().send(route, address, float(depth))
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    while True:
        # 1.3.4 reads the second argument even when querying a route.
        result = client().query(route, timeout=_VERIFY_QUERY_TIMEOUT_S, args=(address, 0.0))
        observed = next(
            (
                float(r.args[1])
                for r in result.replies
                if r.address == route
                and len(r.args) >= 2
                and r.args[0] == address
                and isinstance(r.args[1], (float, int))
            ),
            None,
        )
        if result.ok and observed is not None and abs(observed - depth) <= 0.0001:
            return {
                "ok": True,
                "verified": True,
                "address": route,
                "target": address,
                "depth": depth,
                "observed": observed,
            }
        if result.error_text or time.monotonic() >= deadline:
            return {
                "ok": False,
                "verified": False,
                "observed": observed,
                "error": result.error_text or "Route unconfirmed. Check list_modulations.",
            }


@tool
def list_modulations() -> dict[str, object]:
    """Inspect active modulation routes, their targets, bipolar depths and mute switches."""
    result = client().query("/all_mods")
    if result.error_text:
        return {"ok": False, "error": result.error_text}
    routes: dict[tuple[str, str], dict[str, object]] = {}
    for reply in result.replies:
        if (
            len(reply.args) < 2
            or not isinstance(reply.args[0], str)
            or not isinstance(reply.args[1], (float, int))
        ):
            continue
        muted = reply.address.startswith("/mod/mute/")
        source = reply.address.removeprefix("/mod/").removeprefix("mute/")
        key = (source, reply.args[0])
        row = routes.setdefault(key, {"source": source, "target": reply.args[0]})
        if muted:
            row["muted"] = bool(reply.args[1])
        else:
            row["depth"] = reply.args[1]
    if not routes and not client().ping().first_string():
        return {"ok": False, "error": _osc_error_hint()}
    return {
        "ok": True,
        "routes": [routes[k] for k in sorted(routes)],
        "count": len(routes),
        "note": "Lists routes observed over UDP. An empty patch sends no route packets.",
    }


def _wavetable_address(scene: str, osc: int) -> str | None:
    if scene.lower() not in ("a", "b") or not 1 <= osc <= 3:
        return None
    return f"/wavetable/{scene.lower()}/osc/{osc}/id"


@tool
def get_wavetable(scene: str = "a", osc: int = 1) -> dict[str, object]:
    """Read the current wavetable name and ID. A negative ID means no library ID is available."""
    address = _wavetable_address(scene, osc)
    if address is None:
        return {"ok": False, "error": "Select scene a/b and oscillator 1-3."}
    result = client().query(address)
    if result.first_float() is None:
        return {"ok": False, "error": result.error_text or _osc_error_hint()}
    return {
        "ok": True,
        "address": address,
        "id": result.first_float(),
        "wavetable": result.first_string(),
    }


def _change_wavetable(scene: str, osc: int, step: str, wanted: int | None) -> dict[str, object]:
    before = get_wavetable(scene, osc)
    if not before["ok"]:
        return before
    address = str(before["address"])
    command = address.rsplit("/", 1)[0] + "/" + step
    client().send(command, *(() if wanted is None else (float(wanted),)))
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    while True:
        result = client().query(address, timeout=_VERIFY_QUERY_TIMEOUT_S)
        current = result.first_float()
        if current is not None and (
            current == wanted if wanted is not None else current != before["id"]
        ):
            return {
                "ok": True,
                "verified": True,
                "address": command,
                "id": current,
                "wavetable": result.first_string(),
            }
        if result.error_text or time.monotonic() >= deadline:
            return {
                "ok": False,
                "verified": False,
                "id": current,
                "error": result.error_text or "Wavetable unchanged. Check oscillator type and ID.",
            }


@tool
@edit
def cycle_wavetable(scene: str = "a", osc: int = 1, direction: str = "next") -> dict[str, object]:
    """Step to an adjacent wavetable and confirm the ID changed."""
    steps = {"next": "incr", "incr": "incr", "previous": "decr", "prev": "decr", "decr": "decr"}
    step = steps.get(direction.lower())
    if step is None:
        return {"ok": False, "error": "Use next or previous."}
    return _change_wavetable(scene, osc, step, None)


@tool
@edit
def set_wavetable(wavetable_id: int, scene: str = "a", osc: int = 1) -> dict[str, object]:
    """Select a wavetable by library ID and verify the selection."""
    if not 0 <= wavetable_id <= 1_000_000:
        return {"ok": False, "error": "Supply a nonnegative library ID up to 1000000."}
    return _change_wavetable(scene, osc, "id", wavetable_id)


@tool
def list_tunings(
    search: str = "", kind: str = "", limit: int = 50, offset: int = 0
) -> dict[str, object]:
    """Browse installed Scala scales and keyboard mappings offline, then use load_tuning."""
    if kind not in ("", "scl", "kbm") or not 1 <= limit <= 500 or offset < 0:
        return {
            "ok": False,
            "error": "Select scl/kbm or both (empty), limit 1-500 and a nonnegative offset.",
        }
    root = next(
        r.path.parent / "tuning_library"
        for r in patches.default_patch_roots()
        if r.source == "factory"
    )
    if not root.is_dir():
        return {
            "ok": False,
            "error": "Tuning library missing. Set SURGE_DATA_DIR to the Surge XT data folder.",
        }
    entries = []
    for path in sorted(root.rglob("*")):
        extension = path.suffix.lower().lstrip(".")
        if (
            extension in ("scl", "kbm")
            and (not kind or kind == extension)
            and search.casefold() in path.stem.casefold()
            and path.is_file()
        ):
            entries.append({"name": path.stem, "kind": extension, "path": str(path)})
    page = entries[offset : offset + limit]
    return {
        "ok": True,
        "total": len(entries),
        "count": len(page),
        "tunings": page,
        "next_offset": offset + limit if offset + limit < len(entries) else None,
    }


@tool
def get_tuning() -> dict[str, object]:
    """Read active Scala scale and keyboard mapping labels."""
    scale = client().query("/tuning/scl")
    mapping = client().query("/tuning/kbm")
    if scale.first_string() is None or mapping.first_string() is None:
        return {"ok": False, "error": scale.error_text or mapping.error_text or _osc_error_hint()}
    return {"ok": True, "scale": scale.first_string(), "mapping": mapping.first_string()}


@tool
@edit
def load_tuning(path: str) -> dict[str, object]:
    """Load a local .scl scale or .kbm keyboard mapping and read the active label."""
    target = Path(path).expanduser().resolve()
    kind = target.suffix.lower().lstrip(".")
    if kind not in ("scl", "kbm") or not target.is_file():
        return {"ok": False, "error": "Select an existing .scl or .kbm file visible to Surge XT."}
    address = "/tuning/" + kind
    synth = client()
    before = synth.query(address)
    if before.first_string() is None:
        return {"ok": False, "verified": False, "error": before.error_text or _osc_error_hint()}
    synth.send(address, str(target.with_suffix("")))
    deadline = time.monotonic() + _VERIFY_DEADLINE_S
    observed = before.first_string()
    while (remaining := deadline - time.monotonic()) > 0:
        result = synth.query(address, timeout=min(remaining, _VERIFY_QUERY_TIMEOUT_S))
        if result.error_text:
            return {"ok": False, "verified": False, "path": str(target), "error": result.error_text}
        if label := result.first_string():
            observed = label
            reported = Path(label)
            if (
                reported == target.with_suffix("")
                if reported.is_absolute()
                else reported.name.casefold() == target.stem.casefold()
            ):
                return {"ok": True, "verified": True, "path": str(target), "observed": label}
        time.sleep(0.05)
    return {
        "ok": False,
        "verified": False,
        "path": str(target),
        "observed": observed,
        "error": "Tuning load sent once. Label unconfirmed. Check get_tuning and surge_status.",
    }


def _midi(note: str) -> int:
    return recipes.note_name_to_midi(note)


_playback_lock = threading.Lock()
_playback: threading.Event | None = None
_MAX_AUDITION_SECONDS = 30.0
_MAX_CHORD_NOTES = 32
_MAX_MELODY_NOTES = 256
_SENT = {
    "ok": True,
    "delivery": "sent",
    "verified": False,
    "tip": "Check surge_status and audition the output. Performance messages have no receipt.",
}


def _audition(
    groups: list[list[float]], velocity: int, seconds: float, address: str
) -> dict[str, object]:
    global _playback
    if not 1 <= velocity <= 127 or not 0.05 <= seconds <= _MAX_AUDITION_SECONDS:
        return {"ok": False, "error": "Use velocity 1-127 and a duration of 0.05-30 seconds."}
    if len(groups) * seconds > _MAX_AUDITION_SECONDS:
        return {"ok": False, "error": "Keep the total audition at or below 30 seconds."}
    synth = client()
    stopped = _cancelled.get() or threading.Event()
    with _playback_lock:
        if _playback is not None:
            return {
                "ok": False,
                "error": "An audition is running. Use stop_notes or wait for completion.",
            }
        _playback = stopped
    try:
        for group in groups:
            held = []
            try:
                with _playback_lock:
                    if stopped.is_set():
                        break
                    for pitch in group:
                        synth.send(address, pitch, float(velocity))
                        held.append(pitch)
                stopped.wait(seconds)
            finally:
                for pitch in held:
                    synth.send(address + "/rel", pitch, 0.0)
        return {**_SENT, "stopped": stopped.is_set()}
    finally:
        with _playback_lock:
            _playback = None


@tool
def play_note(note: str = "C3", velocity: int = 100, seconds: float = 1.0) -> dict[str, object]:
    """Play and release one note (C3, F#2, Bb4 or a MIDI number string)."""
    try:
        midi = _midi(note)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {
        **_audition([[float(midi)]], velocity, seconds, "/mnote"),
        "note": note,
        "midi": midi,
        "seconds": seconds,
    }


@tool
def play_chord(notes: list[str], velocity: int = 90, seconds: float = 2.0) -> dict[str, object]:
    """Play and release up to 32 simultaneous notes."""
    if not 1 <= len(notes) <= _MAX_CHORD_NOTES:
        return {"ok": False, "error": "Supply 1-32 notes."}
    try:
        midis = [_midi(n) for n in notes]
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {
        **_audition([[float(n) for n in dict.fromkeys(midis)]], velocity, seconds, "/mnote"),
        "notes": notes,
        "midi": midis,
        "seconds": seconds,
    }


@tool
def play_melody(
    notes: list[str], note_seconds: float = 0.4, velocity: int = 95
) -> dict[str, object]:
    """Play up to 256 notes in order for at most 30 seconds. stop_notes interrupts playback."""
    if not 1 <= len(notes) <= _MAX_MELODY_NOTES:
        return {"ok": False, "error": "Supply 1-256 notes."}
    try:
        midis = [_midi(n) for n in notes]
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {
        **_audition([[float(n)] for n in midis], velocity, note_seconds, "/mnote"),
        "notes": notes,
        "midi": midis,
    }


@tool
def play_frequency(hz: float, seconds: float = 1.0, velocity: int = 90) -> dict[str, object]:
    """Audition a frequency in Hz, including microtonal pitches between MIDI notes."""
    if not 8.176 <= hz <= 12543.854:
        return {"ok": False, "error": "Use a frequency from 8.176 to 12543.854 Hz."}
    return {**_audition([[hz]], velocity, seconds, "/fnote"), "hz": hz}


@tool
def stop_notes(immediate: bool = False) -> dict[str, object]:
    """Interrupt the current audition and release notes. immediate=True also cuts sound tails."""
    with _playback_lock:
        if _playback is not None:
            _playback.set()
        client().send("/allsoundoff" if immediate else "/allnotesoff")
    return dict(_SENT)


@tool
def send_midi_cc(controller: int, value: int, channel: int = 1) -> dict[str, object]:
    """Send a MIDI controller, e.g. modulation wheel CC1 or sustain CC64. Channels are 1-16."""
    if not (1 <= channel <= 16 and 0 <= controller <= 127 and 0 <= value <= 127):
        return {"ok": False, "error": "Use channel 1-16 and controller/value 0-127."}
    client().send("/cc", float(channel - 1), float(controller), float(value))
    return dict(_SENT)


@tool
def pitch_bend(value: float = 0.0, channel: int = 1) -> dict[str, object]:
    """Bend a channel from -1 to 1. Zero returns the wheel to its center."""
    if not 1 <= channel <= 16 or not -1 <= value <= 1:
        return {"ok": False, "error": "Use channel 1-16 and bend -1 to 1."}
    client().send("/pbend", float(channel - 1), float(value))
    return dict(_SENT)


@tool
def send_aftertouch(value: int, channel: int = 1, note: str = "") -> dict[str, object]:
    """Send channel pressure, or polyphonic aftertouch for one named note."""
    if not 1 <= channel <= 16 or not 0 <= value <= 127:
        return {"ok": False, "error": "Use channel 1-16 and pressure 0-127."}
    if note:
        try:
            midi = _midi(note)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        client().send("/poly_at", float(channel - 1), float(midi), float(value))
    else:
        client().send("/chan_at", float(channel - 1), float(value))
    return dict(_SENT)


@tool
@edit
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


@tool
def render_preview(
    notes: list[str],
    seconds: float = 2.0,
    velocity: int = 100,
    patch_path: str = "",
    output_path: str = "preview.wav",
) -> dict[str, object]:
    """Render notes to a WAV file headlessly. Requires the optional surgepy
    bindings; without them this reports exactly how to enable rendering."""
    if not 0.1 <= seconds <= 30 or not 1 <= velocity <= 127 or len(notes) > _MAX_CHORD_NOTES:
        return {
            "ok": False,
            "rendered": False,
            "reason": "Use up to 32 notes, velocity 1-127 and duration 0.1-30 seconds.",
        }
    try:
        midis = [_midi(n) for n in notes] if notes else [48]
    except ValueError as exc:
        return {"ok": False, "rendered": False, "reason": str(exc)}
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
        "1. Install Surge XT 1.3.4 and open it (standalone or DAW plugin).\n"
        "2. Menu -> OSC Settings: enable OSC In (53280) and OSC Out (127.0.0.1:53281).\n"
        "3. Call surge_status, then design_sound -> apply_recipe -> play_chord.\n"
        "4. Refine with set_filter / set_envelope / set_parameter, then save_patch.\n\n"
        "Floats are normalized. Integers use raw values. Use get_parameter to see "
        "Surge XT's display values in real units. Offline tools (patch browsing, "
        "recipes, catalog) work without Surge XT running."
    )


@mcp.resource("surge://parameters")
def parameters_resource() -> str:
    """Curated parameter catalog as text."""
    lines = ["# Surge XT curated parameters", ""]
    for spec in catalog.CATALOG:
        lines.append(
            f"- {spec.key} -> {spec.address} [{spec.section}, {spec.kind}] {spec.description}"
        )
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
    global _config, _client
    parser = argparse.ArgumentParser(
        prog="surge-xt-mcp", description="Surge XT OSC control over MCP"
    )
    parser.add_argument("--doctor", action="store_true", help="Print JSON diagnostics and exit")
    parser.add_argument("--transport", choices=("stdio", "http"), default=_config.transport)
    parser.add_argument("--osc-send-port", type=int, default=_config.osc_send_port)
    parser.add_argument("--osc-recv-port", type=int, default=_config.osc_recv_port)
    args = parser.parse_args()
    if not all(1 <= port <= 65535 for port in (args.osc_send_port, args.osc_recv_port)):
        parser.error("OSC ports must be in 1-65535")
    _config = replace(
        _config,
        transport=args.transport,
        osc_send_port=args.osc_send_port,
        osc_recv_port=args.osc_recv_port,
    )
    try:
        if args.doctor:
            try:
                diagnosis = surge_doctor()
                print(json.dumps(diagnosis, indent=2))
                osc = diagnosis["osc"]
                if not isinstance(osc, dict) or not osc["connected"]:
                    raise SystemExit(1)
            except OSError as exc:
                print(json.dumps({"ok": False, "error": str(exc)}))
                raise SystemExit(1) from exc
        else:
            _run_transport()
    finally:
        if _client is not None:
            _client.close()
            _client = None


def _run_transport() -> None:
    if _config.transport == "http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
