# 0.2.0 release verification

Checked on November 29, 2026 against Surge XT 1.3.4. The package builds as version 0.2.0 and exposes 51 tools, 4 prompts and 3 resources. Earlier records: [instrument controls](instrument-controls.md), [release candidate review](ship-review.md), [readiness notes](readiness.md).

## Results

| Check | Result |
| --- | --- |
| Windows, Python 3.12.14, built wheel installed, disposable Surge XT 1.3.4 CLI, real surgepy | 149 passed, 1 skipped. The skipped test measures audio in an isolated JACK graph on Linux. |
| Windows, Python 3.12.14, built wheel installed, no synth | 146 passed, 4 opt-in synth tests skipped. |
| Windows, Python 3.11, 3.13 and 3.14, fresh environments | 146 passed and 4 skipped on each. |
| Hosted Windows, Ubuntu and macOS runners, Python 3.11 to 3.14, plus the native macOS instrument job | Run for every push. [Pull request checks](https://github.com/RandyNorthrup/surge-xt-mcp/pull/4/checks) |
| Static checks | Ruff lint, Ruff format, strict mypy and actionlint passed. |
| Supply chain | `pip-audit` found no known vulnerabilities in the locked runtime requirements. Gitleaks found no secrets in the Git history or the tracked files. |
| Regression sensitivity | Four injected defects each failed the test that guards them, and each test passed again on the restored source. [Drill transcript](release-drills.md) |

## What the synth test covers

The disposable-synth run drives every one of the 51 registered tools through an MCP stdio client and compares the set of tools it called with the registered set. For this release it also:

- designs "wide evolving pad with reverb", loads the suggested template, applies the 36 steps and the modulation route, and requires `describe_patch` to show what the recipe promised: 7 unison voices, 24.00 cents of detune, an LP 24 dB filter at 900.00 Hz, a 700.0 ms attack, a 3.00 s release, Reverb 2 at 30.00 % mix and a 0.100 Hz LFO on the route;
- applies the FM bell recipe on top of a Classic oscillator and reads back `M1 Ratio` as `C : 5`, which proves the numbered control was validated against the algorithm chosen in the same recipe;
- reads the author of a factory patch offline, searches by a third-party pack name, and sets an effect by the label Surge XT reports;
- applies thirteen requests covering all eleven recipe families, effects and routes, and requires every step and route to be confirmed and the cutoff Surge XT displays to equal the cutoff the recipe names, then applies a scene B recipe and requires scene B to be the active scene;
- reads all 774 parameters of Init Saw one by one and exercises 32 deform writes and all nine extended option families, as in the earlier instrument-control work.

## Recipes on the real engine

Each request below started from Init Saw. Every step was confirmed by readback. The patch was then saved and rendered for 2.5 seconds through surgepy. Peak and RMS are digital file measurements, and the spectral centroid is a rough brightness figure for comparing rows. No speaker output was measured.

| Request | Steps confirmed | Routes | Cutoff shown | Attack | Release | Peak | RMS | Centroid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dark punchy reese bass | 30 of 30 | 0 | 180.00 Hz | 0.0 ms | 120.0 ms | 0.231 | 0.057 | 168 Hz |
| 808 sub | 20 of 20 | 0 | 500.00 Hz | 0.0 ms | 400.0 ms | 0.231 | 0.047 | 450 Hz |
| dark pad | 30 of 30 | 0 | 405.00 Hz | 700.0 ms | 1.80 s | 0.391 | 0.088 | 412 Hz |
| bright pad | 30 of 30 | 0 | 2250.00 Hz | 700.0 ms | 1.80 s | 0.447 | 0.098 | 1397 Hz |
| wide evolving cinematic pad with reverb | 36 of 36 | 1 | 900.00 Hz | 700.0 ms | 3.00 s | 0.312 | 0.069 | 1056 Hz |
| snappy pluck with delay | 27 of 27 | 0 | 500.00 Hz | 0.0 ms | 300.0 ms | 0.097 | 0.008 | 1518 Hz |
| bell | 23 of 23 | 0 | 8000.00 Hz | 0.0 ms | 1.50 s | 0.278 | 0.066 | 4417 Hz |
| lush strings | 24 of 24 | 1 | 2500.00 Hz | 180.0 ms | 500.0 ms | 0.562 | 0.096 | 1679 Hz |
| brass stab | 25 of 25 | 0 | 350.00 Hz | 30.0 ms | 120.0 ms | 0.394 | 0.033 | 542 Hz |
| organ | 28 of 28 | 0 | 8000.00 Hz | 0.0 ms | 60.0 ms | 0.641 | 0.165 | 297 Hz |
| electric piano keys | 21 of 21 | 0 | 3000.00 Hz | 0.0 ms | 350.0 ms | 0.829 | 0.126 | 594 Hz |
| screaming distorted lead with glide | 35 of 35 | 0 | 7000.00 Hz | 0.0 ms | 180.0 ms | 0.686 | 0.190 | 3803 Hz |
| noisy drone | 29 of 29 | 1 | 600.00 Hz | 2.50 s | 5.00 s | 0.345 | 0.067 | 428 Hz |
| wobble bass | 32 of 32 | 1 | 220.00 Hz | 0.0 ms | 120.0 ms | 0.173 | 0.043 | 603 Hz |
| something unknown | 20 of 20 | 0 | 2000.00 Hz | 5.0 ms | 250.0 ms | 0.139 | 0.042 | 739 Hz |
| 808 sub, written to scene B | 20 of 20 | 0 | 500.00 Hz | 0.0 ms | 400.0 ms | 0.229 | 0.048 | 449 Hz |

"Dark" and "bright" move the same pad from a 412 Hz centroid to 1397 Hz. The scene B row shows that a recipe written to scene B sounds: it makes scene B the active scene, and its render matches the scene A sub.

Three problems showed up while this table was being built and were fixed before the figures above were taken. The organ's three partials summed to a peak of 1.115 on a three-note chord, so their levels were lowered. The distortion effect loads with both high cuts at 440 Hz, which left the "screaming distorted lead" at a 365 Hz centroid, so the recipe opens both cuts. A recipe written to scene B left a Single-mode patch playing scene A, so every recipe now selects the scene it shapes.

## Install paths

| Path | Result |
| --- | --- |
| `uvx --from <wheel> surge-xt-mcp --version` | Printed `surge-xt-mcp 0.2.0` from the built wheel in a clean uv environment. |
| `claude mcp add`, `codex mcp add`, `gemini mcp add`, `grok mcp add`, `opencode mcp add`, `code --add-mcp` | Each was run with the README's argument order and wrote the server entry the README shows. Claude Code, Codex, Gemini CLI, Grok CLI and VS Code 1.145.2 were pointed at scratch configuration. OpenCode wrote its global configuration, and the test entry was removed afterwards. |
| Other clients in the README | Configuration follows each client's documentation as read on this date. These clients were not installed for this check. |

## Limits of this evidence

- The live figures come from one Windows machine and the standalone CLI build of Surge XT 1.3.4. The hosted macOS job repeats the tool workflow, the parameter sweep and the recipe families on the official macOS build. DAW hosting was last exercised in the instrument-control work and was not repeated here.
- OSC gives no receipt for notes or MIDI controllers, so those tools are checked by what was sent.
- A recipe is a starting point chosen by rules. The table shows that each one is applied as written and makes sound, not that it matches a listener's idea of the request.
- A second reviewer read the source commit before release. Codex CLI, sandboxed read-only, raised six points. Five led to changes: recipes select their scene, set the LFO shape and amplitude behind a route and switch on the effect slot they fill; `patch_info` rejects a file whose declared XML is cut short; `describe_patch` waits for this server's edits; and `send_midi_cc` no longer claims to be idempotent. The sixth, that a blocked reply port is retried only when a tool is called, is the intended design, and the wording here and in the README now says so. Five attempts to get a review from the Grok CLI in headless mode returned no findings.

## Repeat the checks

```console
uv sync --locked --extra dev --extra render
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
uv build --no-sources
```

For the synth tests, start a **disposable** Surge XT instance with OSC In and Out on its own ports. Set `SURGE_TEST_DISPOSABLE=1`, `SURGE_OSC_SEND_PORT` and `SURGE_OSC_RECV_PORT`. Add `SURGE_TEST_SURFACE=1` for the parameter sweep and the recipe families, `SURGE_TEST_RENDER=1` to require a real surgepy render, and `SURGE_USER_PATCH_DIR` pointing at that instance's private user library for the native-folder save tests. Then run `uv run pytest tests/test_mcp_workflows.py`.
