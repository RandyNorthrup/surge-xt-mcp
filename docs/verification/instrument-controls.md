# Instrument controls

The server exposes 49 MCP tools. The target is the documented OSC interface of Surge XT 1.3.4. The [OSC reference](../OSC.md) maps each command family to its tool. The [performance example](../../README.md#expressive-performance) shows how to play overlapping voices.

## What was exercised

- **Voices.** Start MIDI and frequency notes, address two voices independently, change all five expressions and release with velocity. A timed phrase supports chords, rests, staggered entries and per-note automation. A background score returns an ID for progress checks and score-only stop.
- **Sound design.** Read the live catalog, set and restore raw and friendly controls, switch oscillators and effects, apply all nine option families, and query depth and mute on an individual modulation route. Deform choices depend on the active algorithm. Captures and recipes accept raw option addresses.
- **Libraries.** Step forward and backward by patch or category. Load and save through absolute or synth-user-relative paths. Named saves check a complete FXP. A metadata-named save captures the actual FXP and verifies the destination, including when a DAW defers its unnamed save callback.
- **Tuning.** Browse a custom directory, set or reset the synth's default SCL and KBM folders, and verify their effect by loading relative files. Restore a known 12-tone/A440 reference with two verified loads.
- **Change observation.** A second OSC controller loads a different patch. The client follows it through an independent cursor. Exact-address sampling detects confirmed changes on hosts that omit unsolicited broadcasts. Tests also cover filtered long polls, expiry, overflow, cancellation and pagination.
- **Lifecycle.** Reject invalid scores before the first note. Stop a score while an independently held note continues. Release owned voices on cancellation, send failure, patch change and server shutdown. Local ownership and dispatch results are explicit.

The live workflow compares the names actually called with the entire registered MCP inventory. The separate surface sweep reads all 774 addresses returned by Init Saw, exercises 32 deform writes across both scenes and the relevant oscillator, LFO and effect algorithms, and verifies all nine option families. Captured raw option addresses are edited and restored through the ordinary recipe API.

## Audio and DAW observations

In an isolated Linux JACK graph, the audio test recorded only the native Surge XT instrument's two outputs. A4 measured 440.19 Hz and per-note pitch +12 measured 879.64 Hz. Hard left and right pan exchanged channel RMS values of approximately 0.137 and 0.027. Per-note volume zero reduced both channels below 0.000001 RMS. Pressure and timbre, each routed separately to oscillator pitch, moved the same 440 Hz voice to 583.74 Hz. A frequency note measured 432.13 Hz after restoring standard tuning.

An Ardour 9.8 session hosted the actual Surge XT VST3 on a stereo track. The test set the OSC endpoints in that disposable session's saved plug-in state. All subsequent synth actions went through an MCP stdio client. It loaded Init Sine, changed macro 3 and scene B highpass deform, saved an FXP, and played and bent a held note. In the repeat, the master meter reached −9.69 dBFS. After saving and reopening the DAW session, both control values survived and the master reached −9.82 dBFS. This used Ardour's headless session engine and dummy audio backend.

The complete registered-tool workflow also passed inside the hosted VST3. The plug-in can store an absolute import path as the patch display name. Metadata-based saving now takes only that file's safe basename and publishes the synth-produced bytes in the user library. It avoids issuing an unnamed overwrite for path-like metadata. An exclusive creation reserves the actual destination, so a temporary library entry cannot appear in the next/previous patch sequence.

A Linux test using factory data on a Windows-mounted volume timed out during patch-library refresh. Another mixed-workload run lost the upstream CLI process. The server reported missing readback. The subsequent test used the matching distro synth and native data package, a configurable patch I/O timeout, isolated user directories, and a fresh output filename per run. A later CLI run also exited during the mixed workflow. The final Windows and Linux runs passed after the independent-ID and fresh-reload changes. The cause of the earlier native process exits is unresolved.

An initial macOS mixed-workload test also lost the native CLI. The corrected macOS native workflow and all 774 individual reads subsequently passed against the official macOS distribution on CoreAudio. [Native test run](https://github.com/RandyNorthrup/surge-xt-mcp/actions/runs/46183922615) The final implementation releases gated notes before sending the hard cutoff. The cutoff still goes out when OSC Out is unavailable. The intervening control query has a 100 ms budget and does not constitute an audio acknowledgment.

## Verification results

| Configuration | Result |
| --- | --- |
| Windows, installed package, Surge XT 1.3.4, real surgepy | 109 passed. The isolated JACK audio test was skipped. All 49 tools were called through MCP. |
| Linux, Arch on WSL2, native Surge XT 1.3.4, isolated JACK graph | All 110 tests passed, including the digital audio checks and full parameter sweep. The optional preview tool reported the missing surgepy dependency in this environment. |
| macOS, CoreAudio, official Surge XT 1.3.4 | The native job runs the registered-tool workflow and full instrument control sweep. The implementation check passed both against a CoreAudio virtual output. [Native test results](https://github.com/RandyNorthrup/surge-xt-mcp/actions/runs/46183922615) |
| Windows Streamable HTTP client | The client connected to the running standalone instrument, read the displayed filter cutoff and established a live patch-watch cursor. |
| Portable suite with no running synth | 107 passed. The three opt-in synth checks were skipped. |
| Static checks | Ruff lint, Ruff format, strict mypy and actionlint passed. |
| Regression sensitivity | A disposable mutation sent all per-note expressions to a fixed ID. The existing independent-voices test failed. Byte-for-byte restoration passed. [Drill transcript](voice-id-drill.md) |

A final wording change makes the empty-score limit readable. The portable suite, the complete Windows registered-tool workflow, and the voice-identity regression drill passed again after that edit.

## Repeating the checks

Use a disposable synth. The tests change its patch, performance state and tuning preferences. Point `SURGE_OSC_SEND_PORT` and `SURGE_OSC_RECV_PORT` at that instance and set `SURGE_TEST_DISPOSABLE=1`. Setting `SURGE_USER_PATCH_DIR` explicitly to its private user library enables the native-folder and metadata-named save tests.

- Set `SURGE_TEST_SURFACE=1` for individual reads of the full Init Saw catalog and changes across the oscillator, LFO and effect deform families.
- Set `SURGE_TEST_RENDER=1` to require a real surgepy WAV.
- With the optional JACK-Client and NumPy test dependencies, set `SURGE_TEST_JACK_PORTS` to the two comma-separated output port names of the isolated synth. That test measures all five note expressions.
- The macOS native CI test uses checksum-pinned official synth and data packages and runs on a disposable runner.

Legacy reply parsing and patch notifications are covered by source-derived protocol fixtures. Actual instrument and DAW observations above use 1.3.4. OSC provides no general audio receipt and no interface to arbitrary editor-only actions such as drawing MSEG points.
