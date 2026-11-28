# Surge XT OSC reference (as used by this server)

Verified against the Surge XT source (`src/surge-xt/osc/OpenSoundControl.cpp`, `src/common/globals.h`) in November 2026. Surge XT's own in-app spec (Menu → OSC Settings → Show OSC Specification) remains the authority.

## Compatibility

The live reference target is Surge XT 1.3.4. Version 1.3.0 rejects the current-patch probe and returns parameter text in a different format. Those differences affect connection diagnosis, parameter reads and verified writes. [Surge XT 1.3.0 dispatcher](https://github.com/surge-synthesizer/surge/blob/release_xt_1.3.0/src/surge-xt/osc/OpenSoundControl.cpp)

## Setup

In Surge XT: **Menu → OSC Settings** — enable OSC In (default UDP **53280**) and OSC Out to `127.0.0.1` (default **53281**). The synth must stay open for live tools. Parameter changes from the GUI/DAW are echoed on OSC Out, and queries are answered there.

> **Windows note:** Hyper-V/WSL can reserve UDP ranges that include 53280–53281 (`netsh interface ipv4 show excludedportrange protocol=udp`). If `surge_status` reports a reply-port bind error or queries time out, pick a free pair (for example In `48000`, Out `48001`) in Surge XT's OSC Settings and set `SURGE_OSC_SEND_PORT` / `SURGE_OSC_RECV_PORT` to match, then restart Surge XT. Sending still works when only the reply port is blocked, but readback (`get_parameter`, current patch) needs the reply path.

## Messages used

The implementation follows the [Surge XT 1.3.4 OSC dispatcher](https://github.com/surge-synthesizer/surge/blob/release_xt_1.3.4/src/surge-xt/osc/OpenSoundControl.cpp) and the [effect slot and type definitions](https://github.com/surge-synthesizer/surge/blob/release_xt_1.3.4/src/common/SurgeStorage.h).

| Purpose | OSC address | Arguments or reply |
| --- | --- | --- |
| Read or set a control | `/q/param/...`, `/param/...` | Float parameters use normalized 0–1. Int and bool parameters take raw values as OSC floats. |
| Discover parameters | `/q/all_params` | `/param/...` carries value and display. `/doc/param/...` carries name, kind and internal bounds. |
| Parameter options | e.g. `/param/a/filter/1/cutoff/extend+` | Query the base parameter for supported options and their states. |
| Effect slot type or bypass | `/param/fx/<a,b,send,global>/<1-4>/type` or `.../deactivate` | Type ID or bypass switch. Query slot controls after changing the type. |
| Modulation matrix | `/q/all_mods` | Route depth and mute packets identify both source and target. An empty matrix sends no packets. |
| Route depth or mute | `/mod/[mute/][a/b/]source[/index]` | Target address and signed depth, or 0/1 for the mute switch. Queries include the target. |
| Patch operations | `/q/patch`, `/patch/load`, `/patch/save`, `/patch/random`, `/patch/incr`, `/patch/decr` | Load/save use absolute paths with the final `.fxp` removed. Path operations require files visible to the synth. Save verification needs shared filesystem access. |
| Note on/release | `/mnote`, `/mnote/rel`, `/fnote`, `/fnote/rel` | MIDI note or frequency in Hz, plus velocity 0–127. |
| Performance controls | `/cc`, `/pbend`, `/chan_at`, `/poly_at` | Float arguments. MCP channels 1–16 map to OSC channels 0–15. |
| Silence | `/allnotesoff`, `/allsoundoff` | No arguments. |
| Wavetable | `/wavetable/<a,b>/osc/<1-3>/id`, `.../incr`, `.../decr` | Query ID for the index and name. Setting an ID takes a float. |
| Tuning | `/tuning/scl`, `/tuning/kbm` | Absolute file path without the matching extension. Prefix with `/q` to read the active label. |

The listener accepts replies from the configured IPv4 synth host. It collects matching packets only while a query is active and serializes simultaneous queries on the shared reply port. Surge uses UDP without transaction IDs or a guaranteed count for bulk dumps. Discovery reports observed controls, and targeted edits compare readback against the requested value. Float readback uses a normalized tolerance of 0.0001, or 0.001 for smoothed macros. Integer and switch values must match exactly. Notes and MIDI controller changes have no acknowledgment.

## Live verification (manual, 2 minutes)

1. Open Surge XT standalone, enable OSC In/Out as above, load any factory pad.
2. Start the server (`uv run surge-xt-mcp`) in the MCP Inspector: `npx @modelcontextprotocol/inspector uv run surge-xt-mcp`.
3. Call `surge_status` (expect `connected: true` and the patch path), `play_chord` with `["C3","Eb3","G3"]` (expect sound), `set_parameter` `filter1_cutoff` to `0.2` (expect the sound to darken), then `get_parameter` (expect a display string such as a Hz value).
4. Call `stop_notes`. If step 3 times out, run `surge_doctor` and check the two ports match Surge XT's OSC Settings window.

## OSC functions outside the current MCP surface

The 1.3.4 dispatcher also accepts per-note expression with note IDs, next/previous patch-category commands, default Scala and keyboard-mapping folder changes, and parameter-specific deform writes. The server can list patch categories, load individual tuning files and read advertised option states. Channel pitch bend and aftertouch are available. The current tool set has no dedicated calls for those additional operations. A negative wavetable ID can describe an initial or custom state with no library ID to restore.
