<p align="center">
  <img src="assets/banner.svg" alt="Surge XT MCP — AI sound design and live control for the Surge XT synthesizer" width="100%">
</p>

<p align="center">
  <a href="https://github.com/RandyNorthrup/surge-xt-mcp/actions/workflows/ci.yml"><img src="https://github.com/RandyNorthrup/surge-xt-mcp/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/RandyNorthrup/surge-xt-mcp/releases"><img src="https://img.shields.io/github/v/release/RandyNorthrup/surge-xt-mcp?include_prereleases&label=release" alt="Release"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/MCP-stdio%20%2B%20HTTP-6E56CF" alt="MCP transports">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/checkout-v0.2.0rc2-orange" alt="Checkout version 0.2.0rc2">
</p>

<p align="center"><strong>Describe a sound in plain English. Hear it in Surge XT seconds later.</strong></p>

Surge XT MCP is a professional [Model Context Protocol](https://modelcontextprotocol.io/) server that gives AI assistants (Claude, Cursor, and any MCP client) deep, live control of [Surge XT](https://surge-synthesizer.github.io/), the free open-source hybrid synthesizer. It speaks Surge XT's native Open Sound Control (OSC) protocol, so every move happens in your running synth — in the standalone app or inside your DAW — with float precision, full parameter readback in real units (Hz, seconds, percent), patch browsing across the installed factory and third-party libraries, and an inspectable sound-design recipe engine.

> This checkout has 49 tools. Live control uses Surge XT's OSC interface. WAV rendering uses the optional `surgepy` bindings and NumPy. [Instrument controls and test evidence](docs/verification/instrument-controls.md)

## Highlights

- **Sound design in words** — `design_sound` turns "dark punchy reese bass" or "wide evolving cinematic pad" into an inspectable recipe (address, value, reason for every move). Review it, tweak it, then `apply_recipe`.
- **Live sound shaping** — friendly controls (`set_filter`, `set_envelope`, macros, wavetable cycling, modulation routing) plus a raw `/param/...` escape hatch for Surge XT's full parameter set.
- **Hear every decision** — `play_note`, `play_chord`, and `play_melody` audition over OSC; `get_parameter` reads back Surge XT's own display strings.
- **Whole library at your fingertips** — browse, search, load, step, randomize, and save patches across factory, third-party, and user libraries. Search results have stable ordering and pagination. Works offline for browsing.
- **Honest offline rendering** — `render_preview` renders WAV headlessly when `surgepy` is installed and explains exactly how to enable it when it is not. It never fakes audio.
- **Zero-friction install** — one `uvx` command in your MCP client config. No C++ build, no DAW project changes.

## Quick start

### 1. Install Surge XT and enable OSC

Install [Surge XT 1.3.4](https://surge-synthesizer.github.io/), open it (standalone or as a plugin), then go to **Menu → OSC Settings** and enable:

- **OSC In** on port `53280`
- **OSC Out** to `127.0.0.1` on port `53281`

Surge XT 1.3.4 provides the full live control surface. The server also understands older text parameter replies and patch-load notifications. On legacy OSC it reports which operations were sent and which values the synth confirmed.

Keep Surge XT open while using live tools. Full diagnosis is built in: ask your assistant to run `surge_doctor`.

### 2. Add the server to your MCP client

**Claude Desktop / Cursor** (`claude_desktop_config.json` / `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "surge-xt": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/RandyNorthrup/surge-xt-mcp", "surge-xt-mcp"]
    }
  }
}
```

For this checkout, set the MCP command to the absolute path of its installed `surge-xt-mcp` executable. On Windows it lives in `.venv/Scripts`. On macOS and Linux it lives in `.venv/bin`. Add `--osc-send-port` and `--osc-recv-port` to the arguments when Surge uses custom ports. [Claude Desktop and Cursor examples](examples/)

From the checkout, install test and optional rendering dependencies with `uv sync --locked --extra dev --extra render`. NumPy comes with the render extra. Install compatible Surge Python bindings separately for native WAV output. Check the active configuration before connecting an MCP client. The following example uses ports 48000/48001. Use the ports shown in your synth. The command exits with status 1 if the round trip fails.

```console
uv run surge-xt-mcp --doctor --osc-send-port 48000 --osc-recv-port 48001
```

### 3. Try it

> "Use Surge XT: check the connection, design a dark punchy bass, play a low C riff so I can hear it, then save it as *Midnight Reese*."

## Tools

| Workflow | Tools |
| --- | --- |
| Diagnose OSC and installed libraries | `surge_status`, `surge_doctor` |
| Follow external edits and synth errors | `poll_osc_changes` |
| Browse offline and load, step, randomize or save | `list_patch_categories`, `list_patches`, `load_patch`, `next_patch`, `random_patch`, `save_patch` |
| Find controls and inspect their values | `list_parameters` (curated, offline), `discover_parameters` (live, searchable, paginated), `get_parameter` |
| Edit controls and capture values for A/B comparison | `set_parameter`, `set_parameter_option`, `capture_parameters`, `set_filter`, `set_envelope`, `set_macro` |
| Inspect and edit effects and modulation | `list_effects`, `set_effect`, `list_modulations`, `get_modulation`, `set_modulation` |
| Select oscillator wavetables | `get_wavetable`, `set_wavetable`, `cycle_wavetable` |
| Browse scales, load tunings and select or reset tuning folders | `list_tunings`, `load_tuning`, `get_tuning`, `set_tuning_folder`, `set_standard_tuning` |
| Design and apply a sound | `design_sound`, `apply_recipe` |
| Audition notes and chords, including microtonal pitches | `play_note`, `play_chord`, `play_melody`, `play_frequency`, `stop_notes` |
| Perform with MIDI controllers, bend and pressure | `send_midi_cc`, `pitch_bend`, `send_aftertouch` |
| Hold, shape and release individual voices | `start_note`, `set_note_expression`, `held_notes`, `release_note` |
| Play, monitor and stop a polyphonic score | `play_performance`, `performance_status`, `stop_performance` |
| Render a stereo WAV from a saved patch | `render_preview` |

For example, ask your client to capture filter cutoff and macro 1, add a Spring Reverb to scene A slot 1, then search `discover_parameters` with prefix `/param/fx/a/1/` for the effect's controls. To restore the captured controls, pass the returned steps to `apply_recipe`. Save the full patch to capture effects, routes and settings together. Saving over an existing FXP requires `overwrite=true`.

Float controls use normalized values from 0 to 1. Integer controls take raw indices and switches take 0 or 1. Readback includes the value and display text reported by Surge. Performance tools report `delivery: "sent"` because OSC provides no audio receipt. `stop_notes` can interrupt an active MCP audition. For an immediate sound cutoff use `immediate=true`.

Prompts include `design_a_sound` and `explain_current_patch`. Resources include `surge://guide`, `surge://parameters` and `surge://performance`.

### Expressive performance

Start two notes of the same pitch with `start_note`. Each result includes its own `note_id`. Pass one ID to `set_note_expression` to bend that voice, change its pan or volume, or vary timbre or pressure. Route timbre or polyphonic aftertouch to a destination in the patch to hear those two sources. `release_note` accepts release velocity.

Pass these arguments to `play_performance` to hear two overlapping voices. Times are in beats. Expression times are relative to the start of their note.

```json
{
  "bpm": 100,
  "notes": [
    {"note": "F#3", "duration": 2, "velocity": 94,
     "expression": [{"at": 1, "parameter": "pitch", "value": 2}]},
    {"at": 0.5, "note": "A3", "duration": 1.5, "release_velocity": 48}
  ]
}
```

To follow a patch loaded from another controller, start `poll_osc_changes` with `watch_address="/patch"` and `prefix="/patch"`. Pass its cursor on the next call. The feed labels push notifications and readback changes.

For a longer score, use `background=true`. The tool returns a performance ID immediately. `performance_status` reports progress and the final outcome. `stop_performance` releases only the voices from that score, so individually held notes can continue.

Use `next_patch()` to move within a category and `next_patch(category=true)` to move between categories. A local category with one patch returns directions for reaching another category and keeps held notes playing. Set `use_synth_user_folder=true` to load or save relative to a shared user patch library. A named save verifies a complete FXP. Omitting the name derives the destination from a synth-produced FXP snapshot and verifies the saved file. Existing patches still require `overwrite=true`.

When a parameter supports deform, `get_parameter` returns mode numbers and labels for its active algorithm. Apply one with `set_parameter_option(option="deform")`. JSON object keys are strings. Pass the selected mode as an integer.

`set_tuning_folder` selects the default directory for Scala scales or keyboard mappings. Browse it with `list_tunings(directory=...)` and load a relative file using `load_tuning(use_default_folder=true)`. Use `reset=true` to restore a factory **folder**. Call `set_standard_tuning` to restore concert A at 440 Hz and twelve equal semitones. Surge requires standard tuning for absolute-frequency notes.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `SURGE_OSC_HOST` | `127.0.0.1` | Surge XT host |
| `SURGE_OSC_LISTEN_HOST` | `127.0.0.1` | Local IPv4 reply interface. For LAN control choose the LAN IP and point Surge OSC Out there. |
| `SURGE_OSC_SEND_PORT` | `53280` | Surge XT OSC In port |
| `SURGE_OSC_RECV_PORT` | `53281` | Surge XT OSC Out port (replies) |
| `SURGE_OSC_TIMEOUT` | `2.0` | Query timeout in seconds |
| `SURGE_PATCH_TIMEOUT` | `15.0` | Seconds allowed for patch I/O and library refresh, up to 30 |
| `SURGE_DATA_DIR` / `SURGE_USER_PATCH_DIR` | Platform defaults | Factory data root and user Patches directory for portable or redirected installs |
| `SURGE_PATCH_DIRS` | — | Extra patch folders (path-list separated) |
| `MCP_TRANSPORT` | `stdio` | `stdio` or `http` (Streamable HTTP) |
| `MCP_HTTP_PUBLIC_HOST` | — | Additional hostname accepted from an HTTP client or reverse proxy |
| `MCP_HTTP_HOST` / `MCP_HTTP_PORT` | `127.0.0.1` / `8000` | HTTP bind |

See [`.env.example`](.env.example). Protocol details are in [`docs/OSC.md`](docs/OSC.md); design decisions are in [`PLAN.md`](PLAN.md) and [`PROJECT_BRIEF.md`](PROJECT_BRIEF.md).

## How it works

```text
MCP client (Claude / Cursor)
        |  MCP over stdio or HTTP
        v
surge-xt-mcp (Python, FastMCP)
   |-- patch library scan (.fxp on disk, offline)
   |-- recipe engine (English -> /param moves)
   |-- OSC client --UDP 53280--> Surge XT 1.3.4 (standalone or DAW)
   |<-- replies / display values --UDP 53281--|
   `-- optional surgepy engine -> WAV renders
```

Native WAV rendering runs in a child process so library console output cannot interrupt an MCP stdio session. The destination file is replaced after rendering succeeds. Results include sample rate, peak, RMS and a silence flag.

## Development

```bash
uv sync --extra dev
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
uv run surge-xt-mcp
```

The default suite uses real UDP sockets and MCP clients on stdio and Streamable HTTP. The opt-in integration test changes patches, tuning and performance controls on a disposable Surge XT instance. Set `SURGE_TEST_DISPOSABLE=1`, `SURGE_OSC_SEND_PORT` and `SURGE_OSC_RECV_PORT` for that process. Add `SURGE_TEST_RENDER=1` to require a native render. [Test procedure and results](docs/verification/results.md)

## Roadmap

The next distribution milestone covers versioned packaging and PyPI publication. [Delivery plan](PLAN.md)

## Contributing and license

Issues and pull requests are welcome — see the issue templates. This server is [MIT licensed](LICENSE). Surge XT itself is GPL-3.0-or-later by the Surge Synth Team; this project communicates over OSC and redistributes no Surge XT code. Not affiliated with the Surge Synth Team.
