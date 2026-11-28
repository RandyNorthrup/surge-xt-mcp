# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/), versioning follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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

[Unreleased]: https://github.com/RandyNorthrup/surge-xt-mcp/compare/v0.1.0b0...HEAD
[0.1.0b0]: https://github.com/RandyNorthrup/surge-xt-mcp/releases/tag/v0.1.0b0
