# Production workflow review

Baseline b4d602f, clean working tree, 15 tests passing. Windows standalone Surge XT 1.3.4 returned the Init Saw patch, standard SCL/KBM labels and 2,654 OSC messages for a parameter dump. Modulation dumps can be silent for an empty patch. Surge UDP has no transaction IDs, packet counts or audio acknowledgments.

Extend the existing OSC client for bounded, correlated readback. Reuse the catalog, server, render bridge and patch scanner. Expose discovery, FX, modulation inspection, performance, tuning and wavetable operations through the existing transports. Validate edits before dispatch, compare fresh patch save evidence and keep offline workflows available. Real synth tests must isolate user patch state and report actual coverage. Public distribution remains a separate milestone.

Packaging review found that python-osc 1.9.0 lacks the close method and dispatcher timing option used by the collector. Set the dependency floor to the tested 1.10.3 and identify the expanded wheel as 0.2.0rc1. Exercise installed-wheel tools over stdio and HTTP, compare readback for exact discrete values and account for the synth's macro smoothing. Use separate native and OSC processes for the rendering and live tests.

HTTP setup review found the SDK host checks were initialized for loopback even when a different bind address was selected. Bind and advertised hostnames must reach the same MCP transport with host validation enabled. The SDK minimum now matches the tested 1.30.0 API.
