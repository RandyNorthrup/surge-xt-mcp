# Plan — Surge XT MCP

Product contract: [`PROJECT_BRIEF.md`](PROJECT_BRIEF.md). This file records architecture, verified research, milestones, gates, and delivery evidence.

## Research and version verification (2026-11-28)

- **Surge XT control surfaces** (Surge XT source + manual, fetched this session): full two-way OSC since 1.3.0. Defaults from `src/common/globals.h`: OSC In `53280`, OSC Out `53281`, out IP `127.0.0.1`. Dispatcher in `src/surge-xt/osc/OpenSoundControl.cpp` confirms: `/param/...` normalized floats with `/q` query prefix and `/doc/...` replies; `/q/all_params`, `/q/all_mods`; `/mnote`, `/fnote`, `/pbend`, `/cc`, `/ne`; `/allnotesoff`; `/patch/load|load_user|save|save_user|random|incr|decr` plus `/q/patch`; `/wavetable/<a|b>/osc/<1-3>/...`; `/mod/[mute/][a|b/]<source>[/index]` with (target-address, depth) args; extended options (`abs+`, `enable+`, `extend+`, `tempo_sync+`, `deform+`, portamento options).
- **surgepy** (stubs in `src/surge-python/surgepy`): `createSurge(sampleRate)`, `loadPatch`, `playNote`, `releaseNote`, `process`, `getOutput`, `createMultiBlock`, `processMultiBlock`, `savePatch`. Not in the standard installer; built with `SURGE_BUILD_PYTHON_BINDINGS=ON`. Therefore optional, never required.
- **Patch library** (verified on this machine): `C:\ProgramData\Surge XT\patches_factory` with 3,008 `.fxp` files across Basses/Brass/Chords/FX/Keys/Leads/MPE/Pads/Percussion/Plucks/Polysynths/Sequences/Splits/Templates/Tutorials; user patches under `Documents\Surge XT\Patches`. `.fxp` is a binary container with embedded XML — the server loads/saves through Surge XT itself rather than writing FXP bytes.
- **MCP SDK:** official Python SDK (`mcp`, Tier 1) with FastMCP; `python-osc` (pure Python) for OSC; Pydantic validation. Transports: stdio default, Streamable HTTP optional. Tested with the MCP Inspector pattern and an in-process tool-registry test.
- **Local toolchain:** Python 3.14 (project supports 3.11+), Node 24, uv 0.12, gh 2.87 authenticated as RandyNorthrup. Surge XT data dirs present on this machine.

## Architecture

- `config.py` — env config with Surge-accurate defaults and defensive parsing.
- `osc_client.py` — threaded UDP reply listener + query collector (settle window for Surge's multi-message replies). All note/CC values sent as floats per Surge's type checks.
- `catalog.py` — curated friendly parameters; raw `/param/...` passthrough for the full set; live discovery is the authority (documented beta limitation).
- `patches.py` — cross-platform library scan (factory/thirdparty/user/extra).
- `recipes.py` — deterministic English→recipe rules; note-name parsing with strict validation.
- `render.py` — optional surgepy bridge; explicit unavailable reporting.
- `server.py` — FastMCP tools/resources/prompts; structured dict results; no silent success (readback tips, doctor guidance).

## Milestones

### M1 — Beta core (v0.1.0b0) — this delivery

- Scope: all modules above, 20+ tools, resources/prompts, tests, CI, README/banner/social assets, examples.
- Acceptance: pytest green (catalog/recipes negative cases, temp-library scan, fake-Surge OSC round-trip, MCP registry ≥18 tools); ruff + mypy strict green; server lists tools via MCP client; README commands executed.
- Red drills: invalid note names rejected; unknown parameters rejected; recipe values clamped; OSC timeout reported (not faked) when no Surge replies; render without surgepy reports unavailable.
- Gates: `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`. Deferred with reason: gitleaks/semgrep/pip-audit binaries not installed locally — CI runs pip-audit; secret scanning enabled via GitHub. Owner: maintainer; due: first release hardening.

### M2 — Live-catalog hardening (v0.1.x)

- Sync full catalog from `/q/all_params` + `/doc` replies; type curated helpers from live data; FX-chain helpers; modulation inspection (`/q/mod`, `/q/all_mods`).

### M3 — Distribution (v0.2)

- PyPI publish as `surge-xt-mcp` (owner account action), `uvx surge-xt-mcp` one-liner, release automation, SBOM if demanded.

## Definition of done (per milestone)

Tests + gates green in this session, docs match behavior, CHANGELOG updated, no placeholder production code, deferred gates named with owner and reason.
