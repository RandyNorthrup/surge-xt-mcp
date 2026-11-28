# Production workflow review

Baseline b4d602f, clean working tree, 15 tests passing. Windows standalone Surge XT 1.3.4 returned the Init Saw patch, standard SCL/KBM labels and 2,654 OSC messages for a parameter dump. Modulation dumps can be silent for an empty patch. Surge UDP has no transaction IDs, packet counts or audio acknowledgments.

Extend the existing OSC client for bounded, correlated readback. Reuse the catalog, server, render bridge and patch scanner. Expose discovery, FX, modulation inspection, performance, tuning and wavetable operations through the existing transports. Validate edits before dispatch, compare fresh patch save evidence and keep offline workflows available. Real synth tests must isolate user patch state and report actual coverage. Public distribution remains a separate milestone.

Packaging review found that python-osc 1.9.0 lacks the close method and dispatcher timing option used by the collector. Set the dependency floor to the tested 1.10.3 and identify the expanded wheel as 0.2.0rc1. Exercise installed-wheel tools over stdio and HTTP, compare readback for exact discrete values and account for the synth's macro smoothing. Use separate native and OSC processes for the rendering and live tests.

HTTP setup review found the SDK host checks were initialized for loopback even when a different bind address was selected. Bind and advertised hostnames must reach the same MCP transport with host validation enabled. The SDK minimum now matches the tested 1.30.0 API.

## Instrument controls

Compared the installed 1.3.4 OSC dispatcher, note-ID conversion, GUI deform menus, and tuning loader with the current server. The existing patch, parameter, modulation and tuning paths can be extended. New performance state owns only notes started by this process and must release them on stop, cancellation or shutdown. Folder changes have no OSC readback; a subsequent relative tuning load can verify their effect. Deform choices depend on the active control type.

The implementation also needs source-backed text decoding and fresh patch notifications for older OSC peers, coherent capture/restore of raw option addresses, and safe publication of native user-folder saves. The standard-tuning operation uses a real SCL and KBM pair. An isolated JACK graph can measure voice output directly, and a saved Ardour session can test plug-in state persistence.

The standard CLI can accept external edits without an unsolicited notification. The change feed needs a bounded history, per-client cursor, cancellation and an exact-address readback option. Preserve the distinction between push and readback. The final native work also exercises both ungating and hard silence, and the documented concert-tuning prerequisite for absolute-frequency notes.
