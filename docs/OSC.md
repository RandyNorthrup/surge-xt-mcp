# Surge XT OSC reference (as used by this server)

Verified against the Surge XT source (`src/surge-xt/osc/OpenSoundControl.cpp`, `src/common/globals.h`) in November 2026. Surge XT's own in-app spec (Menu → OSC Settings → Show OSC Specification) remains the authority.

## Setup

In Surge XT: **Menu → OSC Settings** — enable OSC In (default UDP **53280**) and OSC Out to `127.0.0.1` (default **53281**). The synth must stay open for live tools. Parameter changes from the GUI/DAW are echoed on OSC Out, and queries are answered there.

> **Windows note:** Hyper-V/WSL can reserve UDP ranges that include 53280–53281 (`netsh interface ipv4 show excludedportrange protocol=udp`). If `surge_status` reports a reply-port bind error or queries time out, pick a free pair (for example In `48000`, Out `48001`) in Surge XT's OSC Settings and set `SURGE_OSC_SEND_PORT` / `SURGE_OSC_RECV_PORT` to match, then restart Surge XT. Sending still works when only the reply port is blocked, but readback (`get_parameter`, current patch) needs the reply path.

## Messages used

| Purpose | Address | Arguments |
| --- | --- | --- |
| Set parameter | `/param/...` | normalized float 0.0–1.0 |
| Query parameter | `/q/param/...` | — (replies: value + display string + `/doc/...`) |
| Full catalog | `/q/all_params`, `/q/all_mods` | — |
| Current patch | `/q/patch` | — (replies `/patch` + path string) |
| Load patch | `/patch/load` | absolute path without `.fxp` |
| Load user patch | `/patch/load_user` | path relative to user patches, without `.fxp` |
| Save patch | `/patch/save`, `/patch/save_user` | name/path without `.fxp` |
| Browse | `/patch/random`, `/patch/incr`, `/patch/decr` | — |
| Notes | `/mnote`, `/mnote/rel`, `/fnote` | float note/frequency, float velocity |
| Silence | `/allnotesoff`, `/allsoundoff` | — |
| Macros | `/param/macro/1` … `/param/macro/8` | normalized float |
| Modulation | `/mod/[a\|b/]<source>[/index]` | target `/param/...` string, depth float |
| Wavetable | `/wavetable/<a\|b>/osc/<1-3>/incr\|decr\|id` | id float for `id` |

Extended parameter options append `+`, for example `/param/filter_1/cutoff/extend+`. Surge XT answers unknown addresses with an error message on OSC Out; this server surfaces that text instead of guessing.

## Live verification (manual, 2 minutes)

1. Open Surge XT standalone, enable OSC In/Out as above, load any factory pad.
2. Start the server (`uv run surge-xt-mcp`) in the MCP Inspector: `npx @modelcontextprotocol/inspector uv run surge-xt-mcp`.
3. Call `surge_status` (expect `connected: true` and the patch path), `play_chord` with `["C3","Eb3","G3"]` (expect sound), `set_parameter` `filter1_cutoff` to `0.2` (expect the sound to darken), then `get_parameter` (expect a display string such as a Hz value).
4. Call `stop_notes`. If step 3 times out, run `surge_doctor` and check the two ports match Surge XT's OSC Settings window.
