# RC1 verification

Tested November 28, 2026. The Python package builds as version 0.2.0rc1. At that revision macOS execution and publication were pending. [RC2 release review and hosted matrix](ship-review.md)

| Target | Result |
| --- | --- |
| Windows, Python 3.12.14, wheel installed in a fresh environment | 59 tests passed, including both MCP transports and the disposable-synth test with native rendering required |
| Windows, Python 3.11 and 3.13 | 58 passed on each version. The opt-in live synth test was skipped. |
| Linux x86-64, Arch on WSL2, Python 3.11, 3.12 and 3.13 | 58 passed on each version. The opt-in live synth test was skipped. |
| Project gates | pytest, Ruff lint, Ruff format, strict mypy |
| Packaging and supply chain | Built sdist and wheel, installed wheel into a fresh environment, checked entry point, audited locked runtime requirements with pip-audit, checked workflow with actionlint and scanned Git history and tracked edits with gitleaks |
| Failure detection | Removing the fresh-file comparison made the existing-FXP regression test fail. Restoring the original bytes returned it to green. [Drill transcript](save-regression.md) |

## Observed workflows

- Installed Windows standalone 1.3.4 answered on ports 48000/48001. Its live dump contained 774 controls, including eight macros and all 16 effect slots. The library held 637 factory and 2,371 third-party patches.
- A separate official Surge XT 1.3.4 CLI instance handled the mutation tests. Through an actual MCP stdio client, the suite loaded Init Saw, applied a recipe, captured and restored controls, changed a named FX and bypass, edited and muted a modulation route, selected a wavetable, sent notes and performance controls, and loaded a Scala scale and keyboard mapping.
- The HTTP client completed discovery, resource reads, a prompt and tool calls using the configured proxy hostname. Host validation stayed enabled.
- The suite saved a fresh FXP, rejected an accidental overwrite, verified an explicit overwrite, stepped and randomized patches, reloaded the saved patch and read back its oscillator type. A rejected parameter produced an actionable error.
- Real surgepy rendered the saved patch to 11,025 stereo PCM frames at 44,100 Hz. A separate audition produced the 3.5-second Evening Glass pad in the local build folder. The WAV had 154,350 frames, peak 0.1919 and RMS 0.0403. These are digital file measurements. No speaker-output measurement was made.
- The native extension was compiled from the tagged 1.3.4 source and installed only in this checkout's Python 3.12 environment. The Windows build needed the platform filesystem and a UTF-8 filename conversion in the upstream Python adapter. The distributable wheel contains Python code and leaves the native bindings optional. [Upstream bindings](https://github.com/surge-synthesizer/surge/tree/release_xt_1.3.4/src/surge-python)
- Earlier testing exposed a macro readback tolerance that was too tight and an import probe that shared the MCP input pipe. The corrected suite checks smoothed macro values and runs the probe with closed stdin. Earlier combined workflows intermittently missed a keyboard-mapping reply. A fresh instance confirmed all 14 installed mappings individually. Tuning loads now check the reply path first, send the file once, and poll for its label. The final installed wheel passed the combined recipe-to-render journey in three consecutive fresh synth processes. A deterministic dropped-reply test also verifies that only queries are retried. [Tuning drill transcript](tuning-regression.md)

## Repeat the checks

Run the project gates from the checkout.

```console
uv sync --locked --extra dev --extra render
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
uv build --no-sources
```

For live verification, start a **disposable** Surge instance with OSC In and Out enabled. The test changes its current patch, routes, tuning and controller state. Set `SURGE_TEST_DISPOSABLE=1` and set `SURGE_OSC_SEND_PORT` and `SURGE_OSC_RECV_PORT` to that instance's ports. Set `SURGE_TEST_RENDER=1` to require real surgepy and NumPy. Run `uv run pytest tests/test_mcp_workflows.py -k disposable`. To test an installed wheel, set `SURGE_TEST_SERVER_PYTHON` to the Python executable in its environment.

RC2 subsequently completed the hosted matrix. See the release review above for platform results and remaining acceptance work.
