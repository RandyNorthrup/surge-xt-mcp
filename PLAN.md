# Plan — Surge XT MCP

Product contract: [`PROJECT_BRIEF.md`](PROJECT_BRIEF.md). This file records architecture, verified research, milestones, gates, and delivery evidence.

## Research and version verification (2026-11-28)

- **Surge XT control surfaces** (Surge XT source + manual, fetched this session): full two-way OSC since 1.3.0. Defaults from `src/common/globals.h`: OSC In `53280`, OSC Out `53281`, out IP `127.0.0.1`. Dispatcher in `src/surge-xt/osc/OpenSoundControl.cpp` confirms: `/param/...` normalized floats with `/q` query prefix and `/doc/...` replies; `/q/all_params`, `/q/all_mods`; `/mnote`, `/fnote`, `/pbend`, `/cc`, `/ne`; `/allnotesoff`; `/patch/load|load_user|save|save_user|random|incr|decr` plus `/q/patch`; `/wavetable/<a|b>/osc/<1-3>/...`; `/mod/[mute/][a|b/]<source>[/index]` with (target-address, depth) args; extended options (`abs+`, `enable+`, `extend+`, `tempo_sync+`, `deform+`, portamento options).
- **surgepy** (stubs in `src/surge-python/surgepy`): `createSurge(sampleRate)`, `loadPatch`, `playNote`, `releaseNote`, `process`, `getOutput`, `createMultiBlock`, `processMultiBlock`, `savePatch`. Not in the standard installer; built with `SURGE_BUILD_PYTHON_BINDINGS=ON`. Therefore optional, never required.
- **Patch library** (verified on this machine): `C:\ProgramData\Surge XT\patches_factory` with bundled `.fxp` files across Basses/Brass/Chords/FX/Keys/Leads/MPE/Pads/Percussion/Plucks/Polysynths/Sequences/Splits/Templates/Tutorials; user patches under `Documents\Surge XT\Patches`. `.fxp` is a binary container with embedded XML — the server loads/saves through Surge XT itself rather than writing FXP bytes.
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

### M1 — Beta core (v0.1.0b0) — original beta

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

## Release review after M2

The historical M2 checkpoint is preserved at commit `59afcac`. The current ledger extends the instrument workflows. RC2 corrects legacy-protocol diagnostics and OSC query deadlines. Its release review compares the published package, the local wheel, and the upstream OSC surface. Hosted CI builds the source distribution and tests its installed wheel on each configured platform. [Release review](docs/verification/ship-review.md)

## M2 acceptance and verification

The M2 checkout targeted 0.2.0rc1. The installed Windows library contains 637 factory patches and 2,371 third-party patches. Verification covers standalone discovery, a disposable official CLI synth, native audio and both MCP transports. See [readiness](docs/verification/readiness.md) and [verification results](docs/verification/results.md).

## Complete instrument controls

Extend the canonical tools with every documented 1.3.4 OSC command family. Test held-note independence, timed expression, category changes, deformation modes, route inspection and relative tuning loads on an isolated synth. Maintain a command-family map with verification results. [Instrument controls](docs/verification/instrument-controls.md)

```quality-ledger
{
  "schema_version": 1,
  "work": {
    "id": "M2",
    "title": "Production synth workflows",
    "scope_revision": 6,
    "brief": "PROJECT_BRIEF.md",
    "brief_reason": null,
    "rules": [
      {"path": "AGENTS.md", "revision": "1"}
    ],
    "inputs": [
      "pyproject.toml",
      "uv.lock"
    ],
    "environment": {
      "platform": "windows",
      "tools": {
        "pytest": "9.2.0",
        "ruff": "0.17.6",
        "mypy": "2.4.1",
        "python-osc": "1.10.3",
        "mcp": "1.30.0",
        "python": "3.12.14"
      }
    }
  },
  "requirements": [
    {
      "id": "REQ-M2",
      "statement": "Support reliable discovery, editing, performance, and persistence on the standard OSC engine alongside offline tools. Cover the full documented instrument control surface.",
      "priority": "critical",
      "acceptance": [
        "AC-M2"
      ],
      "superseded_by": null
    }
  ],
  "acceptance": [
    {
      "id": "AC-M2",
      "requirement": "REQ-M2",
      "given": "An MCP session, the installed synth or a controlled UDP peer, and a writable patch destination",
      "when": "Users inspect or edit synth state, audition, and save or reload a patch",
      "then": "Tools provide observed state or explicit delivery limits, reject invalid input and expose actionable failures. Users can perform polyphonic note expression, select categories and tuning folders, set supported deform modes and inspect an individual modulation route. Background scores can be monitored and stopped independently. Captured raw options can be restored, and concert tuning can be restored after custom mappings. External changes are observable through independent cursors and exact-address readback.",
      "checks": [
        "behavior",
        "red"
      ],
      "manual_reason": null
    }
  ],
  "tasks": [
    {
      "id": "TASK-M2",
      "purpose": "Extend the existing synth workflows and verify them through MCP, UDP and filesystem checks.",
      "acceptance": [
        "AC-M2"
      ],
      "depends_on": [],
      "changes": [
        {"path": "src/surge_xt_mcp/osc_client.py", "action": "modify"},
        {"path": "src/surge_xt_mcp/config.py", "action": "modify"},
        {"path": "src/surge_xt_mcp/server.py", "action": "modify"},
        {"path": "src/surge_xt_mcp/catalog.py", "action": "modify"},
        {"path": "src/surge_xt_mcp/patches.py", "action": "modify"},
        {"path": "src/surge_xt_mcp/render.py", "action": "modify"},
        {"path": "tests/test_osc_and_server.py", "action": "modify"},
        {"path": "tests/test_patches_config.py", "action": "modify"},
        {"path": "tests/test_catalog_recipes.py", "action": "modify"},
        {"path": ".github/workflows/ci.yml", "action": "modify"},
        {"path": "README.md", "action": "modify"},
        {"path": "docs/OSC.md", "action": "modify"},
        {"path": "CHANGELOG.md", "action": "modify"},
        {"path": ".env.example", "action": "modify"},
        {"path": "tests/test_mcp_workflows.py", "action": "create"},
        {"path": "src/surge_xt_mcp/__init__.py", "action": "modify"},
        {"path": "pyproject.toml", "action": "modify"},
        {"path": "uv.lock", "action": "modify"},
        {"path": "src/surge_xt_mcp/performance.py", "action": "create"},
        {"path": "tests/test_performance_controls.py", "action": "create"},
        {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "action": "create"},
        {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "action": "create"},
        {"path": "tests/native-macos.sh", "action": "create"},
        {"path": "docs/verification/ship-review.md", "action": "modify"}
      ],
      "status": "verified",
      "evidence": [
        "INSTRUMENT-BROWSE-FLOW",
        "INSTRUMENT-BROWSE-VOICE-DRILL"
      ],
      "blocker": null,
      "superseded_by": null
    }
  ],
  "evidence": [
    {
      "id": "REVIEW-M2",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "readiness",
      "status": "stale",
      "command": [],
      "method": "Read the source, baseline tests, product contract and the matching Surge release dispatcher. Checked live dump and empty modulation behavior.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": null,
      "artifact": {"path": "docs/verification/readiness.md", "sha256": "1a2eb5b7176c0db4bd3720304a266cf2b26a7fdd7ba8b17d5aceb2d211319305"},
      "inputs": [
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "PROJECT_BRIEF.md", "sha256": "4f24dc498f03c632ec7737ec8a279cb1635c13756032af5f706d75b20e1bae48"},
        {"path": "pyproject.toml", "sha256": "d9c5d330947d2234fcbc73f765b191fd075403fbadc30b76f2eb3dc9d15dfcf4"},
        {"path": "uv.lock", "sha256": "88fc644046703bed0ba1430dfc4f7ae90c846226c6beda21d2b7d41ad983a374"}
      ],
      "scope_sha256": "0c690f2f6b3e599e06af023e72d477c7f8fadf7da5a0a1432dc256a114d52b7c",
      "red": null,
      "reason": "The packaging inputs changed. The current review covers dependency compatibility and isolated wheel verification."
    },
    {
      "id": "REVIEW-M2-RC1",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "readiness",
      "status": "stale",
      "command": [],
      "method": "Reviewed package compatibility against python-osc 1.9.0 and the installed 1.10.3. Reviewed live data, query correlation, separate synth test targets and native render acceptance.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": null,
      "artifact": {"path": "docs/verification/readiness.md", "sha256": "96f724e63dca19ebf167c7206ac5e2a3703a049049e144d7a1a9d1d6f536c942"},
      "inputs": [
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "pyproject.toml", "sha256": "cd67e858b3ae298cdf56a3243333c43c87815cff91efcb1c0e5b4e705b75c09b"},
        {"path": "uv.lock", "sha256": "77692e935551793373232fb0fac557283d973f71fe0dec678833fbda70e009ac"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": null,
      "reason": "HTTP host configuration and SDK compatibility changed. Repeat readiness and the package, transport and stale-save checks."
    },
    {
      "id": "TEST-M2-RC1",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "behavior",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "pytest",
        "--tb=short"
      ],
      "method": "Ran the full suite using an installed wheel as the MCP server, both transports, a disposable Surge XT CLI instance, and the real native renderer. Inspected the saved patch and decoded the resulting WAV.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/results.md", "sha256": "c243f774e08fba782e8eaadb6189e8402888270f99ee0206be43749afe48298a"},
      "inputs": [
        {"path": ".env.example", "sha256": "47d1212dd6d704abb91d0de594b2578ce5963d54308f66ff68b5dddd47dc8a97"},
        {"path": ".github/workflows/ci.yml", "sha256": "106208580d4340b6e303fe4bb37c0c99c30c8c4b7ef996bcb358197052992cb6"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "1877ddadd37dc2c383fb3ec0616e35089d4bf6dee706145ca8f160f1f3bb97f2"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "README.md", "sha256": "4ba486a80d252694f7576eda938e2fadd0354ef3a6729f2cb84afe3d593405a5"},
        {"path": "docs/OSC.md", "sha256": "8bb0f165b48c53a7223ffe260123521e29fa72a624f30c49c0aaaca139c9316a"},
        {"path": "pyproject.toml", "sha256": "cd67e858b3ae298cdf56a3243333c43c87815cff91efcb1c0e5b4e705b75c09b"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "f89226b0ba29132aa9c69788b975a37110bdddcaad455a5ad617060239186454"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "0eb06e1f36efbf53f1df83709fedef76af78f1c3ab47d9f215dd8465b5b6bc52"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "4c62a00a5e1e5f5c92278641ec4904557a362aff67f77cec1e3411cab5d6a7a2"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "ddb5bd7c2e911ca7e805fb1fc38cf127a403d2fc41c78a543094833327daabb3"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "ceb860f8141df70c3c6177f329b5d7e46919a3eaaff671bff87d243d25952583"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "6b838a25ae6760594263074121c4e4f66c499179598b66d33e83e86d2b0efa13"},
        {"path": "tests/test_osc_and_server.py", "sha256": "95ccac2d45c3e15e6a9fb7d507eb48f7832564b15a07254377ec7f699f52029d"},
        {"path": "tests/test_patches_config.py", "sha256": "0dff3be123dbc015025b3bfde6a417c3232a1f132499b0cde5f6f7806e2be6d2"},
        {"path": "uv.lock", "sha256": "77692e935551793373232fb0fac557283d973f71fe0dec678833fbda70e009ac"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": null,
      "reason": "HTTP host configuration and SDK compatibility changed. Repeat readiness and the package, transport and stale-save checks."
    },
    {
      "id": "DRILL-M2-RC1",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "red",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "python",
        "-"
      ],
      "method": "Ran the same stale-file test against baseline, mutated and restored byte-identical source in a disposable working directory.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/save-regression.md", "sha256": "4e637e9b1224ae8ec86e8f2bb952c280e06e8e012e38f2fbfd0ba882cfe2cce6"},
      "inputs": [
        {"path": ".env.example", "sha256": "47d1212dd6d704abb91d0de594b2578ce5963d54308f66ff68b5dddd47dc8a97"},
        {"path": ".github/workflows/ci.yml", "sha256": "106208580d4340b6e303fe4bb37c0c99c30c8c4b7ef996bcb358197052992cb6"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "1877ddadd37dc2c383fb3ec0616e35089d4bf6dee706145ca8f160f1f3bb97f2"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "README.md", "sha256": "4ba486a80d252694f7576eda938e2fadd0354ef3a6729f2cb84afe3d593405a5"},
        {"path": "docs/OSC.md", "sha256": "8bb0f165b48c53a7223ffe260123521e29fa72a624f30c49c0aaaca139c9316a"},
        {"path": "pyproject.toml", "sha256": "cd67e858b3ae298cdf56a3243333c43c87815cff91efcb1c0e5b4e705b75c09b"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "f89226b0ba29132aa9c69788b975a37110bdddcaad455a5ad617060239186454"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "0eb06e1f36efbf53f1df83709fedef76af78f1c3ab47d9f215dd8465b5b6bc52"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "4c62a00a5e1e5f5c92278641ec4904557a362aff67f77cec1e3411cab5d6a7a2"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "ddb5bd7c2e911ca7e805fb1fc38cf127a403d2fc41c78a543094833327daabb3"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "ceb860f8141df70c3c6177f329b5d7e46919a3eaaff671bff87d243d25952583"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "6b838a25ae6760594263074121c4e4f66c499179598b66d33e83e86d2b0efa13"},
        {"path": "tests/test_osc_and_server.py", "sha256": "95ccac2d45c3e15e6a9fb7d507eb48f7832564b15a07254377ec7f699f52029d"},
        {"path": "tests/test_patches_config.py", "sha256": "0dff3be123dbc015025b3bfde6a417c3232a1f132499b0cde5f6f7806e2be6d2"},
        {"path": "uv.lock", "sha256": "77692e935551793373232fb0fac557283d973f71fe0dec678833fbda70e009ac"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": {
        "mutation": "Remove the before/after file identity comparison for FXP verification.",
        "baseline_exit": 0,
        "mutated_exit": 1,
        "restored_exit": 0,
        "expected_diagnostic": "assert not server.save_patch(str(target), user=False, overwrite=True)[\"saved\"]",
        "observed_diagnostic": "assert not server.save_patch(str(target), user=False, overwrite=True)[\"saved\"]",
        "before": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "ceb860f8141df70c3c6177f329b5d7e46919a3eaaff671bff87d243d25952583"}
        ],
        "mutated": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "a9ba276ccf0900e89f0ddd3bdaf3617edbe459e73385bbedea3290b34dd3def9"}
        ],
        "after": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "ceb860f8141df70c3c6177f329b5d7e46919a3eaaff671bff87d243d25952583"}
        ]
      },
      "reason": "HTTP host configuration and SDK compatibility changed. Repeat readiness and the package, transport and stale-save checks."
    },
    {
      "id": "REVIEW-M2-HTTP",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "readiness",
      "status": "stale",
      "command": [],
      "method": "Checked the runtime dependency floor, configured HTTP bind and advertised authority, and repeated the stdio/HTTP client tests.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": null,
      "artifact": {"path": "docs/verification/readiness.md", "sha256": "0065344ec528fb258d13b6223bd2b555ca4839a8922aa602ff969b69de023f5b"},
      "inputs": [
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "pyproject.toml", "sha256": "e579c72fa867d79b1c36fd45829b6807d5549a49eb8121e6648efa2de7cc8b26"},
        {"path": "uv.lock", "sha256": "ee1861574af1f3054e21c71d4c6357ffd4b8bacbc80fe221a7f5694bfc7b7503"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": null,
      "reason": "The instrument functionality scope changed. Run the expanded workflow and tests."
    },
    {
      "id": "TEST-M2-FINAL",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "behavior",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "pytest",
        "--tb=short"
      ],
      "method": "Ran the suite with the final wheel, configured HTTP authority, real disposable synth and native renderer. Repeated the portable tests on Windows and Linux and inspected the results.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/results.md", "sha256": "b8efa48b6097559f5680b0c16b5417da49452987355e18b9b75246faf194058e"},
      "inputs": [
        {"path": ".env.example", "sha256": "059728c9d3ddca81903e8c2ee5e7fddc4ae55323894f1f3433b4e2e97b1d4cd7"},
        {"path": ".github/workflows/ci.yml", "sha256": "106208580d4340b6e303fe4bb37c0c99c30c8c4b7ef996bcb358197052992cb6"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "1877ddadd37dc2c383fb3ec0616e35089d4bf6dee706145ca8f160f1f3bb97f2"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "README.md", "sha256": "b8c53c470609a89438f62e676fb9f7adbafc76555466b70dca7252cb23b7e381"},
        {"path": "docs/OSC.md", "sha256": "8bb0f165b48c53a7223ffe260123521e29fa72a624f30c49c0aaaca139c9316a"},
        {"path": "pyproject.toml", "sha256": "e579c72fa867d79b1c36fd45829b6807d5549a49eb8121e6648efa2de7cc8b26"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "f89226b0ba29132aa9c69788b975a37110bdddcaad455a5ad617060239186454"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "afb7f4fba9ab5b698c2a956eb814b54373290f15a047d4c16f98bb4d30434217"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "4c62a00a5e1e5f5c92278641ec4904557a362aff67f77cec1e3411cab5d6a7a2"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "ddb5bd7c2e911ca7e805fb1fc38cf127a403d2fc41c78a543094833327daabb3"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "60b4a1790c4a8e532cc59762d1b299fed00ca61030fdedc066ee06feeb8b96f9"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "9b9d28a22f3e6b9f1162ae88a0159e1a69eb10ebd437eb99545971129605089c"},
        {"path": "tests/test_osc_and_server.py", "sha256": "95ccac2d45c3e15e6a9fb7d507eb48f7832564b15a07254377ec7f699f52029d"},
        {"path": "tests/test_patches_config.py", "sha256": "0dff3be123dbc015025b3bfde6a417c3232a1f132499b0cde5f6f7806e2be6d2"},
        {"path": "uv.lock", "sha256": "ee1861574af1f3054e21c71d4c6357ffd4b8bacbc80fe221a7f5694bfc7b7503"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": null,
      "reason": "The tuning readback implementation and its regression test changed. Re-run the installed-wheel workflow, platform tests and lost-reply drill."
    },
    {
      "id": "DRILL-M2-FINAL",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "red",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "python",
        "-"
      ],
      "method": "Removed stale-file protection from a disposable final source copy. The same assertion failed and passed after restoration.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/save-regression.md", "sha256": "6c5ac29cd80ac34bf16836740edcc2f951218b9474db510fed41639bb4571dfd"},
      "inputs": [
        {"path": ".env.example", "sha256": "059728c9d3ddca81903e8c2ee5e7fddc4ae55323894f1f3433b4e2e97b1d4cd7"},
        {"path": ".github/workflows/ci.yml", "sha256": "106208580d4340b6e303fe4bb37c0c99c30c8c4b7ef996bcb358197052992cb6"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "1877ddadd37dc2c383fb3ec0616e35089d4bf6dee706145ca8f160f1f3bb97f2"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "README.md", "sha256": "b8c53c470609a89438f62e676fb9f7adbafc76555466b70dca7252cb23b7e381"},
        {"path": "docs/OSC.md", "sha256": "8bb0f165b48c53a7223ffe260123521e29fa72a624f30c49c0aaaca139c9316a"},
        {"path": "pyproject.toml", "sha256": "e579c72fa867d79b1c36fd45829b6807d5549a49eb8121e6648efa2de7cc8b26"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "f89226b0ba29132aa9c69788b975a37110bdddcaad455a5ad617060239186454"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "afb7f4fba9ab5b698c2a956eb814b54373290f15a047d4c16f98bb4d30434217"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "4c62a00a5e1e5f5c92278641ec4904557a362aff67f77cec1e3411cab5d6a7a2"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "ddb5bd7c2e911ca7e805fb1fc38cf127a403d2fc41c78a543094833327daabb3"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "60b4a1790c4a8e532cc59762d1b299fed00ca61030fdedc066ee06feeb8b96f9"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "9b9d28a22f3e6b9f1162ae88a0159e1a69eb10ebd437eb99545971129605089c"},
        {"path": "tests/test_osc_and_server.py", "sha256": "95ccac2d45c3e15e6a9fb7d507eb48f7832564b15a07254377ec7f699f52029d"},
        {"path": "tests/test_patches_config.py", "sha256": "0dff3be123dbc015025b3bfde6a417c3232a1f132499b0cde5f6f7806e2be6d2"},
        {"path": "uv.lock", "sha256": "ee1861574af1f3054e21c71d4c6357ffd4b8bacbc80fe221a7f5694bfc7b7503"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": {
        "mutation": "Remove the before/after file identity comparison for FXP verification.",
        "baseline_exit": 0,
        "mutated_exit": 1,
        "restored_exit": 0,
        "expected_diagnostic": "assert not server.save_patch(str(target), user=False, overwrite=True)[\"saved\"]",
        "observed_diagnostic": "assert not server.save_patch(str(target), user=False, overwrite=True)[\"saved\"]",
        "before": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "60b4a1790c4a8e532cc59762d1b299fed00ca61030fdedc066ee06feeb8b96f9"}
        ],
        "mutated": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "d328b1a3a5f8a5c820b74392421a741766d1f7f61e9fb00505ef699ed7a4744d"}
        ],
        "after": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "60b4a1790c4a8e532cc59762d1b299fed00ca61030fdedc066ee06feeb8b96f9"}
        ]
      },
      "reason": "The tuning readback implementation and its regression test changed. Re-run the installed-wheel workflow, platform tests and lost-reply drill."
    },
    {
      "id": "TEST-M2-TUNING",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "behavior",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "pytest",
        "--tb=short"
      ],
      "method": "59 tests passed against the installed wheel and real audio engine. Repeated the live journey twice more and ran 58 portable tests per runtime on Windows and Linux. Confirmed all 14 installed keyboard mapping labels individually.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/results.md", "sha256": "70e4b9f57c0e6b2d7c48d570c4f9f0d23eaba31cfd5ba9347bf7d20de88a80ed"},
      "inputs": [
        {"path": ".env.example", "sha256": "059728c9d3ddca81903e8c2ee5e7fddc4ae55323894f1f3433b4e2e97b1d4cd7"},
        {"path": ".github/workflows/ci.yml", "sha256": "106208580d4340b6e303fe4bb37c0c99c30c8c4b7ef996bcb358197052992cb6"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "05d7c50fe03722f19f1e96ba2194deb221735bc12fd503332e0e9fe1b66c1ce8"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "README.md", "sha256": "b8c53c470609a89438f62e676fb9f7adbafc76555466b70dca7252cb23b7e381"},
        {"path": "docs/OSC.md", "sha256": "8bb0f165b48c53a7223ffe260123521e29fa72a624f30c49c0aaaca139c9316a"},
        {"path": "pyproject.toml", "sha256": "e579c72fa867d79b1c36fd45829b6807d5549a49eb8121e6648efa2de7cc8b26"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "f89226b0ba29132aa9c69788b975a37110bdddcaad455a5ad617060239186454"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "afb7f4fba9ab5b698c2a956eb814b54373290f15a047d4c16f98bb4d30434217"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "4c62a00a5e1e5f5c92278641ec4904557a362aff67f77cec1e3411cab5d6a7a2"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "ddb5bd7c2e911ca7e805fb1fc38cf127a403d2fc41c78a543094833327daabb3"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "66d0d3dcda10ec359d9106e302eeaf86b32f808d926cf7d0100c1b2facced8e6"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "c1e8665ef35cce1faea0c3aaa3cde4dc93e0696ca903dd5b50ee27728c59ce11"},
        {"path": "tests/test_osc_and_server.py", "sha256": "5dd458ffa1c35b5ee078553fb88947584bfd4016e80ee17940cf0b15770e84f4"},
        {"path": "tests/test_patches_config.py", "sha256": "0dff3be123dbc015025b3bfde6a417c3232a1f132499b0cde5f6f7806e2be6d2"},
        {"path": "uv.lock", "sha256": "ee1861574af1f3054e21c71d4c6357ffd4b8bacbc80fe221a7f5694bfc7b7503"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": null,
      "reason": "The instrument functionality scope changed. Run the expanded workflow and tests."
    },
    {
      "id": "DRILL-M2-TUNING",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "red",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "python",
        "-"
      ],
      "method": "The isolated mutation aborted on a single missing reply. The assertion failed with the mutation and passed after byte-for-byte restoration.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/tuning-regression.md", "sha256": "a0f426a80a837cb57a1dbd33566a8429001cf6c2d3a5930aba65528182a7660b"},
      "inputs": [
        {"path": ".env.example", "sha256": "059728c9d3ddca81903e8c2ee5e7fddc4ae55323894f1f3433b4e2e97b1d4cd7"},
        {"path": ".github/workflows/ci.yml", "sha256": "106208580d4340b6e303fe4bb37c0c99c30c8c4b7ef996bcb358197052992cb6"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "05d7c50fe03722f19f1e96ba2194deb221735bc12fd503332e0e9fe1b66c1ce8"},
        {"path": "PROJECT_BRIEF.md", "sha256": "aa82c75588525c64d475bac1d60a6461f9db6ceafa4d2673388e1eba19b3dd77"},
        {"path": "README.md", "sha256": "b8c53c470609a89438f62e676fb9f7adbafc76555466b70dca7252cb23b7e381"},
        {"path": "docs/OSC.md", "sha256": "8bb0f165b48c53a7223ffe260123521e29fa72a624f30c49c0aaaca139c9316a"},
        {"path": "pyproject.toml", "sha256": "e579c72fa867d79b1c36fd45829b6807d5549a49eb8121e6648efa2de7cc8b26"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "f89226b0ba29132aa9c69788b975a37110bdddcaad455a5ad617060239186454"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "afb7f4fba9ab5b698c2a956eb814b54373290f15a047d4c16f98bb4d30434217"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "4c62a00a5e1e5f5c92278641ec4904557a362aff67f77cec1e3411cab5d6a7a2"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "ddb5bd7c2e911ca7e805fb1fc38cf127a403d2fc41c78a543094833327daabb3"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "66d0d3dcda10ec359d9106e302eeaf86b32f808d926cf7d0100c1b2facced8e6"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "c1e8665ef35cce1faea0c3aaa3cde4dc93e0696ca903dd5b50ee27728c59ce11"},
        {"path": "tests/test_osc_and_server.py", "sha256": "5dd458ffa1c35b5ee078553fb88947584bfd4016e80ee17940cf0b15770e84f4"},
        {"path": "tests/test_patches_config.py", "sha256": "0dff3be123dbc015025b3bfde6a417c3232a1f132499b0cde5f6f7806e2be6d2"},
        {"path": "uv.lock", "sha256": "ee1861574af1f3054e21c71d4c6357ffd4b8bacbc80fe221a7f5694bfc7b7503"}
      ],
      "scope_sha256": "87be41acbae34908acf9d85e69246dc15360c0d3b23705d04ccc3a25d9deb327",
      "red": {
        "mutation": "Return failure immediately after the first missing tuning readback packet.",
        "baseline_exit": 0,
        "mutated_exit": 1,
        "restored_exit": 0,
        "expected_diagnostic": "assert server.load_tuning(str(path))[\"verified\"]",
        "observed_diagnostic": "assert server.load_tuning(str(path))[\"verified\"]",
        "before": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "66d0d3dcda10ec359d9106e302eeaf86b32f808d926cf7d0100c1b2facced8e6"}
        ],
        "mutated": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "d41c5c0f91bcca60e94fbfa3254a47136d9f029a6a1b9edf75d55084ad7bf140"}
        ],
        "after": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "66d0d3dcda10ec359d9106e302eeaf86b32f808d926cf7d0100c1b2facced8e6"}
        ]
      },
      "reason": "The instrument functionality scope changed. Run the expanded workflow and tests."
    },
    {
      "id": "REVIEW-INSTRUMENT",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "readiness",
      "status": "stale",
      "command": [],
      "method": "Compared the canonical modules, OSC dispatch branches, live receipts and control-specific UI semantics with the requested instrument coverage.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": null,
      "artifact": {"path": "docs/verification/readiness.md", "sha256": "29ee5f3d366b742317a9a68beec4abadc67b055e7b2ff665bc78ad6d75bc4a56"},
      "inputs": [
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "PROJECT_BRIEF.md", "sha256": "dd98d757a3f68254aac98fe8b6fbba9184b0337ecce074b06fefb7e61f159230"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "30c0011ebc6e5967ec4f5b2e16599dca4e0f1c8af64206796a9872ead7669625",
      "red": null,
      "reason": "Scope now includes dynamic score control, native user-directory saves, raw options and standard tuning. Recheck readiness and behavior."
    },
    {
      "id": "REVIEW-FULL-OSC",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "readiness",
      "status": "stale",
      "command": [],
      "method": "Reviewed upstream dispatcher coverage, passive notifications, recorded audio, raw option validation, file-backed standard tuning and the independent native synth fixtures.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": null,
      "artifact": {"path": "docs/verification/readiness.md", "sha256": "666b1085a1ca5b4aab3a1eaa78a344b82c5a9cc8fa589f5a346b1ebd86af4540"},
      "inputs": [
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "PROJECT_BRIEF.md", "sha256": "162c05966fa277edbd0cef96ba688d81be715c88b6b9689848d73bff62f81d40"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "e8af2e4f32b3c64dad2775f5428b4fc9fb1aa41dd05df9d71b311b2c0f3ac962",
      "red": null,
      "reason": "External change observation and the note-release handoff were added. Validate the extended instrument surface."
    },
    {
      "id": "REVIEW-OSC-OBSERVATION",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "readiness",
      "status": "pass",
      "command": [],
      "method": "Reviewed bounded cursor behavior, missing unsolicited notifications, independent timed and held voices, the authentic synth data and measured digital output.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": null,
      "artifact": {"path": "docs/verification/readiness.md", "sha256": "aa297dd4a8882a9b664a0257403bd895f9949f8abdc029ce44c5b82e99dfe00e"},
      "inputs": [
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
      "red": null,
      "reason": null
    },
    {
      "id": "INSTRUMENT-BEHAVIOR",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "behavior",
      "status": "stale",
      "command": [
        "python",
        "-m",
        "pytest",
        "--tb=short",
        "-rP"
      ],
      "method": "Ran the entire Windows suite against the installed wheel, with real surgepy and the official OSC synth. Ran the full Linux suite with the native synth, two private JACK output channels and the control sweep. Confirmed the VST3 workflow, session recall and audio meters inside Ardour.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/instrument-controls.md", "sha256": "3f621dfe0308584b31676faa39d6f947bbcd09790e0eb123ed1ba206aac4de22"},
      "inputs": [
        {"path": ".env.example", "sha256": "b9e7f7f1c8dbeff83ea5aab658ba49de8c6281a05977965616a000b6336aab80"},
        {"path": ".github/workflows/ci.yml", "sha256": "77f1a292d2fe2db2806104714518596f9f359feb1ec00709771c13f8cdaae53b"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "9470c22f5988b0b7e26db1ebe1efda1345ec615dd1e6641275201879bfc0c78a"},
        {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
        {"path": "README.md", "sha256": "9509d75633e26392c67ff8b398df39606c0bb821a1350a0677aef2641cd58816"},
        {"path": "docs/OSC.md", "sha256": "83c429a8164a73ec45f42f3afe86a93ef35541870e9d82e21f7d1ad241af207f"},
        {"path": "docs/verification/ship-review.md", "sha256": "da91bce2badc8807f8e7236c9aa1c21ee4a3bdf44d52f4fd4fd89307c5cf97da"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "b77c771142b0a4ae0dc8abb5c959fc8a7ce8a92ed21b75f19823e5aea64fe149"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "66d53fc65af502df6ddcf2767733d73bd6ece2367aeb7163da9ca83214d1c7ba"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "8f69848829761616e171dbc862795d8dcfa5d9ee2023abe3221fda532f4fc4c8"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "bfbe308b410b7d1cc975388f1ec802423d1f3813c820c784ad791d997db47e69"},
        {"path": "src/surge_xt_mcp/performance.py", "sha256": "3671701203d4464b3928c863d810ee4335d9d5455d8dd1dc82b24b13ab449c7d"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"},
        {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "sha256": "c87b8ba562a381ed44f99dcb5a2f4e41a58d1934e1a317b79c90cc7a22a59f06"},
        {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "sha256": "b357148326c735b90dde064eed42ab996bfa66e845054afc3936990974032ed6"},
        {"path": "tests/native-macos.sh", "sha256": "1b1eb659876820df3804e78f24d39897acba48930be8392aebc2e2c8a50adc85"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "58b404c345f387a74be6839bf6c0468549fa6f9ef5df75fc2455395b0cd041c4"},
        {"path": "tests/test_osc_and_server.py", "sha256": "1f2ae91e1f07abd0693ded8d0de0b967caa9b297929008fe13c4a95bc9134835"},
        {"path": "tests/test_patches_config.py", "sha256": "d056efe370a2d206183049bbcb52663f7cc0d469241f88bb48fdfe79834d732b"},
        {"path": "tests/test_performance_controls.py", "sha256": "e02a1983f87e92e183a783e99fa5fa695eb9f55b12579809f035975e4930db11"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
      "red": null,
      "reason": "The empty-score validation text changed. The portable and real-synth workflow tests and identity drill were rerun."
    },
    {
      "id": "INSTRUMENT-VOICE-DRILL",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "red",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "--no-sync",
        "python",
        "build/instrument-test/drill.py"
      ],
      "method": "Mutated the outgoing voice ID in an isolated copy. The independent voice assertion failed as expected. Restored the exact bytes and retested.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/voice-id-drill.md", "sha256": "bca8bf4efe67665c3742aab8694c59485f215b6aec3cc7c1dd28535945c3d563"},
      "inputs": [
        {"path": ".env.example", "sha256": "b9e7f7f1c8dbeff83ea5aab658ba49de8c6281a05977965616a000b6336aab80"},
        {"path": ".github/workflows/ci.yml", "sha256": "77f1a292d2fe2db2806104714518596f9f359feb1ec00709771c13f8cdaae53b"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "9470c22f5988b0b7e26db1ebe1efda1345ec615dd1e6641275201879bfc0c78a"},
        {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
        {"path": "README.md", "sha256": "9509d75633e26392c67ff8b398df39606c0bb821a1350a0677aef2641cd58816"},
        {"path": "docs/OSC.md", "sha256": "83c429a8164a73ec45f42f3afe86a93ef35541870e9d82e21f7d1ad241af207f"},
        {"path": "docs/verification/ship-review.md", "sha256": "da91bce2badc8807f8e7236c9aa1c21ee4a3bdf44d52f4fd4fd89307c5cf97da"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "b77c771142b0a4ae0dc8abb5c959fc8a7ce8a92ed21b75f19823e5aea64fe149"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "66d53fc65af502df6ddcf2767733d73bd6ece2367aeb7163da9ca83214d1c7ba"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "8f69848829761616e171dbc862795d8dcfa5d9ee2023abe3221fda532f4fc4c8"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "bfbe308b410b7d1cc975388f1ec802423d1f3813c820c784ad791d997db47e69"},
        {"path": "src/surge_xt_mcp/performance.py", "sha256": "3671701203d4464b3928c863d810ee4335d9d5455d8dd1dc82b24b13ab449c7d"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"},
        {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "sha256": "c87b8ba562a381ed44f99dcb5a2f4e41a58d1934e1a317b79c90cc7a22a59f06"},
        {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "sha256": "b357148326c735b90dde064eed42ab996bfa66e845054afc3936990974032ed6"},
        {"path": "tests/native-macos.sh", "sha256": "1b1eb659876820df3804e78f24d39897acba48930be8392aebc2e2c8a50adc85"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "58b404c345f387a74be6839bf6c0468549fa6f9ef5df75fc2455395b0cd041c4"},
        {"path": "tests/test_osc_and_server.py", "sha256": "1f2ae91e1f07abd0693ded8d0de0b967caa9b297929008fe13c4a95bc9134835"},
        {"path": "tests/test_patches_config.py", "sha256": "d056efe370a2d206183049bbcb52663f7cc0d469241f88bb48fdfe79834d732b"},
        {"path": "tests/test_performance_controls.py", "sha256": "e02a1983f87e92e183a783e99fa5fa695eb9f55b12579809f035975e4930db11"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
      "red": {
        "mutation": "Send the per-note expression to a fixed note ID.",
        "baseline_exit": 0,
        "mutated_exit": 1,
        "restored_exit": 0,
        "expected_diagnostic": "assert (f\"/ne/{parameter}\", (901.0, value)) in synth.packets",
        "observed_diagnostic": "assert (f\"/ne/{parameter}\", (901.0, value)) in synth.packets",
        "before": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"}
        ],
        "mutated": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "12c67e374edf4bca431719c6a16c792f5b48e6e391cda986864b47348d2cf977"}
        ],
        "after": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"}
        ]
      },
      "reason": "The empty-score validation text changed. The portable and real-synth workflow tests and identity drill were rerun."
    },
    {
      "id": "INSTRUMENT-CLIENT-CHECK",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "behavior",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "--no-sync",
        "python",
        "build/instrument-test/with_host.py",
        "-m",
        "pytest",
        "tests/test_mcp_workflows.py",
        "-k",
        "disposable_synth",
        "--tb=short"
      ],
      "method": "Rechecked the documented empty-score error, the portable suite and all registered MCP calls on the real Windows synth after the wording correction. The report also records the full platform, DAW and digital-audio observations.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/instrument-controls.md", "sha256": "85eee71951bb21e9b2f6de6b6d1aafd8d060223f39514724af931cc9253901c9"},
      "inputs": [
        {"path": ".env.example", "sha256": "b9e7f7f1c8dbeff83ea5aab658ba49de8c6281a05977965616a000b6336aab80"},
        {"path": ".github/workflows/ci.yml", "sha256": "77f1a292d2fe2db2806104714518596f9f359feb1ec00709771c13f8cdaae53b"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "9470c22f5988b0b7e26db1ebe1efda1345ec615dd1e6641275201879bfc0c78a"},
        {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
        {"path": "README.md", "sha256": "9509d75633e26392c67ff8b398df39606c0bb821a1350a0677aef2641cd58816"},
        {"path": "docs/OSC.md", "sha256": "83c429a8164a73ec45f42f3afe86a93ef35541870e9d82e21f7d1ad241af207f"},
        {"path": "docs/verification/ship-review.md", "sha256": "da91bce2badc8807f8e7236c9aa1c21ee4a3bdf44d52f4fd4fd89307c5cf97da"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "b77c771142b0a4ae0dc8abb5c959fc8a7ce8a92ed21b75f19823e5aea64fe149"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "66d53fc65af502df6ddcf2767733d73bd6ece2367aeb7163da9ca83214d1c7ba"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "8f69848829761616e171dbc862795d8dcfa5d9ee2023abe3221fda532f4fc4c8"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "bfbe308b410b7d1cc975388f1ec802423d1f3813c820c784ad791d997db47e69"},
        {"path": "src/surge_xt_mcp/performance.py", "sha256": "ccb41674094adab4bfe99a85c911392681426828352e8a32aee3f48e7f34b95a"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"},
        {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "sha256": "c87b8ba562a381ed44f99dcb5a2f4e41a58d1934e1a317b79c90cc7a22a59f06"},
        {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "sha256": "b357148326c735b90dde064eed42ab996bfa66e845054afc3936990974032ed6"},
        {"path": "tests/native-macos.sh", "sha256": "1b1eb659876820df3804e78f24d39897acba48930be8392aebc2e2c8a50adc85"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "58b404c345f387a74be6839bf6c0468549fa6f9ef5df75fc2455395b0cd041c4"},
        {"path": "tests/test_osc_and_server.py", "sha256": "1f2ae91e1f07abd0693ded8d0de0b967caa9b297929008fe13c4a95bc9134835"},
        {"path": "tests/test_patches_config.py", "sha256": "d056efe370a2d206183049bbcb52663f7cc0d469241f88bb48fdfe79834d732b"},
        {"path": "tests/test_performance_controls.py", "sha256": "e02a1983f87e92e183a783e99fa5fa695eb9f55b12579809f035975e4930db11"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
      "red": null,
      "reason": "Local category stepping and cross-platform path comparisons changed. Rechecked the registered tools, live browse directions and voice identity."
    },
    {
      "id": "INSTRUMENT-FINAL-VOICE-DRILL",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "red",
      "status": "stale",
      "command": [
        "uv",
        "run",
        "--no-sync",
        "python",
        "build/instrument-test/drill.py"
      ],
      "method": "Repeated the two-voice mutation test against the final source copy, saw the expected assertion and restored the original bytes.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/voice-id-drill.md", "sha256": "7c57b9c5e4014d50078c138910d7dbc5b76b85a7af96a3756af02b44b7a4248a"},
      "inputs": [
        {"path": ".env.example", "sha256": "b9e7f7f1c8dbeff83ea5aab658ba49de8c6281a05977965616a000b6336aab80"},
        {"path": ".github/workflows/ci.yml", "sha256": "77f1a292d2fe2db2806104714518596f9f359feb1ec00709771c13f8cdaae53b"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "9470c22f5988b0b7e26db1ebe1efda1345ec615dd1e6641275201879bfc0c78a"},
        {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
        {"path": "README.md", "sha256": "9509d75633e26392c67ff8b398df39606c0bb821a1350a0677aef2641cd58816"},
        {"path": "docs/OSC.md", "sha256": "83c429a8164a73ec45f42f3afe86a93ef35541870e9d82e21f7d1ad241af207f"},
        {"path": "docs/verification/ship-review.md", "sha256": "da91bce2badc8807f8e7236c9aa1c21ee4a3bdf44d52f4fd4fd89307c5cf97da"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "b77c771142b0a4ae0dc8abb5c959fc8a7ce8a92ed21b75f19823e5aea64fe149"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "66d53fc65af502df6ddcf2767733d73bd6ece2367aeb7163da9ca83214d1c7ba"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "8f69848829761616e171dbc862795d8dcfa5d9ee2023abe3221fda532f4fc4c8"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "bfbe308b410b7d1cc975388f1ec802423d1f3813c820c784ad791d997db47e69"},
        {"path": "src/surge_xt_mcp/performance.py", "sha256": "ccb41674094adab4bfe99a85c911392681426828352e8a32aee3f48e7f34b95a"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"},
        {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "sha256": "c87b8ba562a381ed44f99dcb5a2f4e41a58d1934e1a317b79c90cc7a22a59f06"},
        {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "sha256": "b357148326c735b90dde064eed42ab996bfa66e845054afc3936990974032ed6"},
        {"path": "tests/native-macos.sh", "sha256": "1b1eb659876820df3804e78f24d39897acba48930be8392aebc2e2c8a50adc85"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "58b404c345f387a74be6839bf6c0468549fa6f9ef5df75fc2455395b0cd041c4"},
        {"path": "tests/test_osc_and_server.py", "sha256": "1f2ae91e1f07abd0693ded8d0de0b967caa9b297929008fe13c4a95bc9134835"},
        {"path": "tests/test_patches_config.py", "sha256": "d056efe370a2d206183049bbcb52663f7cc0d469241f88bb48fdfe79834d732b"},
        {"path": "tests/test_performance_controls.py", "sha256": "e02a1983f87e92e183a783e99fa5fa695eb9f55b12579809f035975e4930db11"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
      "red": {
        "mutation": "Send the per-note expression to a fixed note ID.",
        "baseline_exit": 0,
        "mutated_exit": 1,
        "restored_exit": 0,
        "expected_diagnostic": "assert (f\"/ne/{parameter}\", (901.0, value)) in synth.packets",
        "observed_diagnostic": "assert (f\"/ne/{parameter}\", (901.0, value)) in synth.packets",
        "before": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"}
        ],
        "mutated": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "12c67e374edf4bca431719c6a16c792f5b48e6e391cda986864b47348d2cf977"}
        ],
        "after": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "25de81ce2fb811c56b8ca4b0993060c08b07532b665f1161bcda44aa40167659"}
        ]
      },
      "reason": "Local category stepping and cross-platform path comparisons changed. Rechecked the registered tools, live browse directions and voice identity."
    },
    {
      "id": "INSTRUMENT-BROWSE-FLOW",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "behavior",
      "status": "pass",
      "command": [
        "uv",
        "run",
        "pytest",
        "--tb=short"
      ],
      "method": "Verified the installed Windows package and the Linux suite with the real synth, including direct and native library browsing, all registered tools and the parameter sweep. Verified the complete workflow separately in the Ardour VST3 session.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/instrument-controls.md", "sha256": "215f00050019a782491f512da483042f411fb39d9e9c067151631af5b930cdb5"},
      "inputs": [
        {"path": ".env.example", "sha256": "b9e7f7f1c8dbeff83ea5aab658ba49de8c6281a05977965616a000b6336aab80"},
        {"path": ".github/workflows/ci.yml", "sha256": "77f1a292d2fe2db2806104714518596f9f359feb1ec00709771c13f8cdaae53b"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "8e4101b4b7efbca3104ea06bf68c1e2e696db62e29b2558ce0ef6f3c6827a3da"},
        {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
        {"path": "README.md", "sha256": "829421a68a344c5ffca177fde6673b969252d0b5f99c2b808ba11643144982eb"},
        {"path": "docs/OSC.md", "sha256": "b1d7b8f2dd87bdbb6aa91b771cd46ca863166677875a3cbff150ad9e314dc17d"},
        {"path": "docs/verification/ship-review.md", "sha256": "da91bce2badc8807f8e7236c9aa1c21ee4a3bdf44d52f4fd4fd89307c5cf97da"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "b77c771142b0a4ae0dc8abb5c959fc8a7ce8a92ed21b75f19823e5aea64fe149"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "66d53fc65af502df6ddcf2767733d73bd6ece2367aeb7163da9ca83214d1c7ba"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "8f69848829761616e171dbc862795d8dcfa5d9ee2023abe3221fda532f4fc4c8"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "b1bdc6d81e40e8f57cf58168554b2947beb10635b5cd82a96480e796f8860b86"},
        {"path": "src/surge_xt_mcp/performance.py", "sha256": "ccb41674094adab4bfe99a85c911392681426828352e8a32aee3f48e7f34b95a"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "3303d8c588e128e672e0bde8ac00d6d29b0bad5dc0c75dadd207bb801ef8307c"},
        {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "sha256": "c87b8ba562a381ed44f99dcb5a2f4e41a58d1934e1a317b79c90cc7a22a59f06"},
        {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "sha256": "b357148326c735b90dde064eed42ab996bfa66e845054afc3936990974032ed6"},
        {"path": "tests/native-macos.sh", "sha256": "1b1eb659876820df3804e78f24d39897acba48930be8392aebc2e2c8a50adc85"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "0e197e07b9e2c4ef589a0ce78143e767907b0456cd2d696a177bc54305734cc5"},
        {"path": "tests/test_osc_and_server.py", "sha256": "1f2ae91e1f07abd0693ded8d0de0b967caa9b297929008fe13c4a95bc9134835"},
        {"path": "tests/test_patches_config.py", "sha256": "d056efe370a2d206183049bbcb52663f7cc0d469241f88bb48fdfe79834d732b"},
        {"path": "tests/test_performance_controls.py", "sha256": "738c033ef67a311b4e3253fa85b7a7c0b009676b51fbe91c562373e698d2e7c6"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
      "red": null,
      "reason": null
    },
    {
      "id": "INSTRUMENT-BROWSE-VOICE-DRILL",
      "acceptance": [
        "AC-M2"
      ],
      "kind": "red",
      "status": "pass",
      "command": [
        "uv",
        "run",
        "--no-sync",
        "python",
        "build/instrument-test/drill.py"
      ],
      "method": "The disposable fixed-ID mutation fails the independent voices check. Restoring the original source restores a pass.",
      "environment": {
        "platform": "windows",
        "tools": {
          "mcp": "1.30.0",
          "mypy": "2.4.1",
          "pytest": "9.2.0",
          "python": "3.12.14",
          "python-osc": "1.10.3",
          "ruff": "0.17.6"
        }
      },
      "exit_code": 0,
      "artifact": {"path": "docs/verification/voice-id-drill.md", "sha256": "d5512f50237f88d62afdc2f00ff15c0501172f4814b2ad1f1619652105458dc3"},
      "inputs": [
        {"path": ".env.example", "sha256": "b9e7f7f1c8dbeff83ea5aab658ba49de8c6281a05977965616a000b6336aab80"},
        {"path": ".github/workflows/ci.yml", "sha256": "77f1a292d2fe2db2806104714518596f9f359feb1ec00709771c13f8cdaae53b"},
        {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
        {"path": "CHANGELOG.md", "sha256": "8e4101b4b7efbca3104ea06bf68c1e2e696db62e29b2558ce0ef6f3c6827a3da"},
        {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
        {"path": "README.md", "sha256": "829421a68a344c5ffca177fde6673b969252d0b5f99c2b808ba11643144982eb"},
        {"path": "docs/OSC.md", "sha256": "b1d7b8f2dd87bdbb6aa91b771cd46ca863166677875a3cbff150ad9e314dc17d"},
        {"path": "docs/verification/ship-review.md", "sha256": "da91bce2badc8807f8e7236c9aa1c21ee4a3bdf44d52f4fd4fd89307c5cf97da"},
        {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
        {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
        {"path": "src/surge_xt_mcp/catalog.py", "sha256": "b77c771142b0a4ae0dc8abb5c959fc8a7ce8a92ed21b75f19823e5aea64fe149"},
        {"path": "src/surge_xt_mcp/config.py", "sha256": "66d53fc65af502df6ddcf2767733d73bd6ece2367aeb7163da9ca83214d1c7ba"},
        {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "8f69848829761616e171dbc862795d8dcfa5d9ee2023abe3221fda532f4fc4c8"},
        {"path": "src/surge_xt_mcp/patches.py", "sha256": "b1bdc6d81e40e8f57cf58168554b2947beb10635b5cd82a96480e796f8860b86"},
        {"path": "src/surge_xt_mcp/performance.py", "sha256": "ccb41674094adab4bfe99a85c911392681426828352e8a32aee3f48e7f34b95a"},
        {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
        {"path": "src/surge_xt_mcp/server.py", "sha256": "3303d8c588e128e672e0bde8ac00d6d29b0bad5dc0c75dadd207bb801ef8307c"},
        {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "sha256": "c87b8ba562a381ed44f99dcb5a2f4e41a58d1934e1a317b79c90cc7a22a59f06"},
        {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "sha256": "b357148326c735b90dde064eed42ab996bfa66e845054afc3936990974032ed6"},
        {"path": "tests/native-macos.sh", "sha256": "1b1eb659876820df3804e78f24d39897acba48930be8392aebc2e2c8a50adc85"},
        {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
        {"path": "tests/test_mcp_workflows.py", "sha256": "0e197e07b9e2c4ef589a0ce78143e767907b0456cd2d696a177bc54305734cc5"},
        {"path": "tests/test_osc_and_server.py", "sha256": "1f2ae91e1f07abd0693ded8d0de0b967caa9b297929008fe13c4a95bc9134835"},
        {"path": "tests/test_patches_config.py", "sha256": "d056efe370a2d206183049bbcb52663f7cc0d469241f88bb48fdfe79834d732b"},
        {"path": "tests/test_performance_controls.py", "sha256": "738c033ef67a311b4e3253fa85b7a7c0b009676b51fbe91c562373e698d2e7c6"},
        {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
      ],
      "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
      "red": {
        "mutation": "Send the per-note expression to a fixed note ID.",
        "baseline_exit": 0,
        "mutated_exit": 1,
        "restored_exit": 0,
        "expected_diagnostic": "assert (f\"/ne/{parameter}\", (901.0, value)) in synth.packets",
        "observed_diagnostic": "assert (f\"/ne/{parameter}\", (901.0, value)) in synth.packets",
        "before": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "3303d8c588e128e672e0bde8ac00d6d29b0bad5dc0c75dadd207bb801ef8307c"}
        ],
        "mutated": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "3ba8f1780f5a47e1d52a26395706b7e9313c7811330b76819b0d4188f321b406"}
        ],
        "after": [
          {"path": "src/surge_xt_mcp/server.py", "sha256": "3303d8c588e128e672e0bde8ac00d6d29b0bad5dc0c75dadd207bb801ef8307c"}
        ]
      },
      "reason": null
    }
  ],
  "checkpoint": {
    "scope_sha256": "3edbd13d3947972bc98c90ef223c6785b3ebac2616dd2d797b26957d699ef566",
    "inputs": [
      {"path": ".env.example", "sha256": "b9e7f7f1c8dbeff83ea5aab658ba49de8c6281a05977965616a000b6336aab80"},
      {"path": ".github/workflows/ci.yml", "sha256": "77f1a292d2fe2db2806104714518596f9f359feb1ec00709771c13f8cdaae53b"},
      {"path": "AGENTS.md", "sha256": "bdc6fd02d31f7c204f06791aa63bd6a44ee08c4c4b88f8e472975f2f48bdc711"},
      {"path": "CHANGELOG.md", "sha256": "8e4101b4b7efbca3104ea06bf68c1e2e696db62e29b2558ce0ef6f3c6827a3da"},
      {"path": "PROJECT_BRIEF.md", "sha256": "d2eda313376c20f5e56ac433ec8895c53686f56811d300f5b2dd3e734dbcd657"},
      {"path": "README.md", "sha256": "829421a68a344c5ffca177fde6673b969252d0b5f99c2b808ba11643144982eb"},
      {"path": "docs/OSC.md", "sha256": "b1d7b8f2dd87bdbb6aa91b771cd46ca863166677875a3cbff150ad9e314dc17d"},
      {"path": "docs/verification/ship-review.md", "sha256": "da91bce2badc8807f8e7236c9aa1c21ee4a3bdf44d52f4fd4fd89307c5cf97da"},
      {"path": "pyproject.toml", "sha256": "cca21747c2c6ed199d3103406903612c9a9c38b9fcc1ab14a3d2a41d90ef4cae"},
      {"path": "src/surge_xt_mcp/__init__.py", "sha256": "a30ed46e1e7b8b01cf1901b1ee2ff4c1b8d727d94dee147fbb1da3a62e797315"},
      {"path": "src/surge_xt_mcp/catalog.py", "sha256": "b77c771142b0a4ae0dc8abb5c959fc8a7ce8a92ed21b75f19823e5aea64fe149"},
      {"path": "src/surge_xt_mcp/config.py", "sha256": "66d53fc65af502df6ddcf2767733d73bd6ece2367aeb7163da9ca83214d1c7ba"},
      {"path": "src/surge_xt_mcp/osc_client.py", "sha256": "8f69848829761616e171dbc862795d8dcfa5d9ee2023abe3221fda532f4fc4c8"},
      {"path": "src/surge_xt_mcp/patches.py", "sha256": "b1bdc6d81e40e8f57cf58168554b2947beb10635b5cd82a96480e796f8860b86"},
      {"path": "src/surge_xt_mcp/performance.py", "sha256": "ccb41674094adab4bfe99a85c911392681426828352e8a32aee3f48e7f34b95a"},
      {"path": "src/surge_xt_mcp/render.py", "sha256": "4dd7d51b223990a071a804484f844642609c02cd58f295103de43ba5e854929c"},
      {"path": "src/surge_xt_mcp/server.py", "sha256": "3303d8c588e128e672e0bde8ac00d6d29b0bad5dc0c75dadd207bb801ef8307c"},
      {"path": "src/surge_xt_mcp/tunings/12-tone-equal.scl", "sha256": "c87b8ba562a381ed44f99dcb5a2f4e41a58d1934e1a317b79c90cc7a22a59f06"},
      {"path": "src/surge_xt_mcp/tunings/concert-a440.kbm", "sha256": "b357148326c735b90dde064eed42ab996bfa66e845054afc3936990974032ed6"},
      {"path": "tests/native-macos.sh", "sha256": "1b1eb659876820df3804e78f24d39897acba48930be8392aebc2e2c8a50adc85"},
      {"path": "tests/test_catalog_recipes.py", "sha256": "1af6dd9c7142e771d640034cb4173711c0770426c6a8eee254ec699e0366d288"},
      {"path": "tests/test_mcp_workflows.py", "sha256": "0e197e07b9e2c4ef589a0ce78143e767907b0456cd2d696a177bc54305734cc5"},
      {"path": "tests/test_osc_and_server.py", "sha256": "1f2ae91e1f07abd0693ded8d0de0b967caa9b297929008fe13c4a95bc9134835"},
      {"path": "tests/test_patches_config.py", "sha256": "d056efe370a2d206183049bbcb52663f7cc0d469241f88bb48fdfe79834d732b"},
      {"path": "tests/test_performance_controls.py", "sha256": "738c033ef67a311b4e3253fa85b7a7c0b009676b51fbe91c562373e698d2e7c6"},
      {"path": "uv.lock", "sha256": "746b55c6ad0d453e0ef7d6496e6f8790758d20cdb586d644e156fb468fec8363"}
    ],
    "environment": {
      "platform": "windows",
      "tools": {
        "mcp": "1.30.0",
        "mypy": "2.4.1",
        "pytest": "9.2.0",
        "python": "3.12.14",
        "python-osc": "1.10.3",
        "ruff": "0.17.6"
      }
    },
    "verified_tasks": [
      "TASK-M2"
    ],
    "pending_operations": [],
    "next_action": "Audition Night Relay or use the expressive score example with a running instrument.",
    "source_revision": "35ebe7b2b0a0624917e6cdeab1f746ed3548c1e6"
  }
}
```
