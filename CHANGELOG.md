# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/), versioning follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

- Added a bounded change feed for GUI and external-controller edits with independent client cursors and long polling.
- Added exact-address readback monitoring for hosts that omit change broadcasts. Same-path patch reloads now require fresh path transitions, and repeated audition notes get independent IDs.
- Added independent held voices, all five per-note expressions, release velocity and beat-based polyphonic playback. Cancellation and patch changes release the affected voices.
- Added category navigation, native user-folder and metadata-named patch saves, individual modulation-route queries, default tuning folder selection/reset, relative tuning loads and concert-pitch restoration.
- Local patch stepping follows the sounding patch's category after saves or file imports. A single-patch category preserves held notes and explains how to switch categories.
- Added verified active-algorithm deform controls, legacy OSC text parameter decoding and patch notifications, XDG user-library discovery and a separate timeout for patch I/O.

- The second 0.2.0 release candidate reports the 1.3.0 legacy-protocol response with upgrade guidance, includes queue time in OSC query deadlines and corrects the package summary. The verified live target is Surge XT 1.3.4.

- Added live parameter discovery, restorable parameter captures, extended switches, effect selection by name/ID and bypass, modulation inspection and verified routing, wavetable selection, Scala library browsing and tuning loads with bounded readback retries.
- Added pitch bend, MIDI CC, aftertouch and frequency audition. Cancelling an audition releases held notes. Clients can interrupt a melody and cut sounding tails while other tools run.
- Patch searches support pagination and portable library roots. Loading verifies the reported patch path. Saving checks a fresh complete FXP and requires explicit overwrite for an existing file.
- Bounded the OSC collector and correlated replies to the active query. Added a configurable LAN reply interface, finite timeouts and CLI diagnostics. Recipes validate all steps before sending.
- Isolated optional native rendering from MCP stdio and preserved existing WAVs on failure. Added packaged-client, native-render and disposable-synth verification, plus a blocking CI dependency audit.

## [0.1.0b2] - 2026-11-28

### Fixed

- `set_macro` now verifies by polling readback (Surge XT smooths macro
  values, so immediate reads showed stale values) and reports `verified`,
  the observed value, and the display string.
- `save_patch` and user-relative `load_patch` use absolute paths and
  `save_patch` verifies the .fxp file exists on disk. Surge XT's
  save_user/load_user could glue the file name onto the folder path
  (writing `Patches<Name>.fxp` next to the folder) on some systems.
- Added a regression test proving verify-after-write confirms fresh values
  and honestly reports stale ones. Full live sweep (all 23 tools plus
  resources and prompts) passes against a running Surge XT.

## [0.1.0b1] - 2026-11-28

### Fixed

- Parameter addresses corrected to Surge XT's real OSC scheme
  (`/param/<scene>/<section>/...`, e.g. `/param/a/filter/1/cutoff`), verified
  against a live `/q/all_params` dump (774 parameters). The b0 catalog used
  invented addresses that Surge XT rejected.
- Wire kinds are now honored: float params are normalized 0.0-1.0, int
  params (oscillator type, play mode, octave, unison voices) take raw
  values, and bools take 0/1. `set_parameter` rejects out-of-kind values
  (e.g. 0.5 for oscillator type) before sending, and discovers kinds for
  raw addresses from Surge XT's `/doc` replies.
- Modulation source names corrected to Surge XT tags (`vlfo_1`, `aeg`,
  `vel`, `mw`, ...) with per-scene prefixes only where Surge requires them.
- Writes are verified: `set_parameter`, `apply_recipe`, `set_filter`, and
  `set_envelope` poll Surge XT until it confirms each value and report
  `verified`, the observed value, and Surge's display string. Unconfirmed
  writes report `ok: false` with the last seen state instead of silent
  success (Surge applies OSC sets asynchronously, so naive readbacks lag).

## [0.1.0b0] - 2026-11-28

### Added

- MCP server (Python, FastMCP) with stdio and Streamable HTTP transports.
- Live OSC control for standard Surge XT 1.3+ installs: status/doctor,
  patch load/save/random/step, parameter get/set with display readback,
  filter/envelope/macro helpers, wavetable cycling, modulation routing.
- English-to-recipe sound design (`design_sound` + `apply_recipe`) with
  transparent, inspectable parameter moves.
- Offline patch-library browsing across factory, third-party, and user
  patches, plus a curated parameter catalog resource.
- Audition tools (`play_note`, `play_chord`, `play_melody`, `stop_notes`).
- Optional headless WAV rendering via surgepy with honest unavailable
  reporting when the bindings are not installed.
- Professional public-repo setup: README banner/badges, social preview
  artwork, client config examples, CI matrix, issue/PR templates.

[Unreleased]: https://github.com/RandyNorthrup/surge-xt-mcp/compare/v0.1.0b2...HEAD
[0.1.0b2]: https://github.com/RandyNorthrup/surge-xt-mcp/releases/tag/v0.1.0b2
[0.1.0b1]: https://github.com/RandyNorthrup/surge-xt-mcp/releases/tag/v0.1.0b1
[0.1.0b0]: https://github.com/RandyNorthrup/surge-xt-mcp/releases/tag/v0.1.0b0
