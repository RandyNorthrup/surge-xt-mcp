# 0.2.0 release review

Historical snapshot of commit `3fc2deb`. [Current instrument functionality](instrument-controls.md)

## Release recommendation

Ready for prerelease feedback on the documented Surge XT 1.3.4 workflows. Hold a blanket stable or full-feature-parity claim. Users working inside a DAW and native synth users on macOS or Linux still need representative live acceptance tests. Per-note expression and the other uncovered OSC controls require an explicit scope decision before advertising full parity.

| RC2 verification | Observed result |
| --- | --- |
| Installed wheel on Windows, Python 3.12 | All 61 tests passed, including a disposable Surge XT 1.3.4 instance and native audio rendering. Wheel SHA-256: `40df54b95ce2d5c380d608373cb3ba7efe4eb3eb1b157f4cee32600043f535cc`. |
| Hosted Windows, macOS and Ubuntu, Python 3.11–3.13 | All nine jobs passed on the implementation commit. Each ran 60 tests and skipped the opt-in live test. Runtime dependency audits reported no known vulnerabilities. [CI results](https://github.com/RandyNorthrup/surge-xt-mcp/actions/runs/46180029515) |
| Claude Code 2.1.288 on Windows | Its own MCP health check reported Connected when launched against the installed wheel through stdio in an isolated local configuration. No model-driven session or DAW listening test was performed. |
| Release status | Candidate under review in [draft PR 4](https://github.com/RandyNorthrup/surge-xt-mcp/pull/4). |

## What the song exercised

The Night Relay capture contains 147 calls covering all 38 registered MCP tools on Surge XT 1.3.4. It used real OSC and rendered 78 stereo clips. The score, sequencing and mastering ran outside the MCP server. The capture exercised two deliberate rejection cases. [Song evidence](night-relay.md)

An independent Windows test installed the RC1 wheel whose SHA-256 is `e3f7eb343120512550f602496ac88d03d3524da89e254ba08c6453e5bbba6148`. The audit compared all nine packaged Python files to the checkout. With an isolated official 1.3.4 CLI synth on Init Saw, the client paged through 774 live addresses and queried each individually over MCP. All 774 returned finite values matching the bulk read within 0.001. All 127 distinct addresses represented by the curated catalog were present. The client also read both resources and requested both prompts. This measures one patch's readable surface. The write tests sample parameter types, effects, modulation and performance controls.

## Where coverage ends

| Area | Evidence and boundary |
| --- | --- |
| Protocol versions | The official 1.3.0 source rejects `/q/patch` and returns strings for parameter queries. The 1.3.4 protocol returns typed values. Use 1.3.4 for the verified live workflow. The legacy diagnostic regression uses the upstream response. |
| Advanced performance | The server has channel pitch bend, channel/polyphonic pressure and timed note auditions. Surge also has addressed per-note expression for pitch, pan, volume, pressure and timbre. The MCP server does not expose that interface. |
| Other OSC operations | Category stepping, setting the default tuning directories and writing parameter-specific deform modes remain outside the tool set. An absolute patch or tuning path and parameter option inspection cover related user workflows. |
| Music hosts and clients | Claude Code connected over stdio. SDK clients exercised both transports. A real DAW plug-in session, Claude Desktop and Cursor workflows still need separate acceptance evidence. |
| Native audio | Windows native rendering was verified with separately built surgepy. The universal Python wheel leaves surgepy optional. CI's portable suite exercises the unavailable-renderer path. |
| Assurance | UDP delivery has no performance acknowledgment. Local audio measurements verify native renders. The project has no basis for promising that every live instrument configuration or every Surge UI operation has been exercised. |

[Upstream 1.3.0 query dispatcher](https://github.com/surge-synthesizer/surge/blob/release_xt_1.3.0/src/surge-xt/osc/OpenSoundControl.cpp) · [Upstream 1.3.4 OSC dispatcher](https://github.com/surge-synthesizer/surge/blob/release_xt_1.3.4/src/surge-xt/osc/OpenSoundControl.cpp)

## Corrections for RC2

Two regression tests failed on the initial candidate. An OSC query could wait behind another request and then send after consuming its entire timeout. The second test received the exact legacy patch-query rejection and found no actionable version guidance. RC2 bounds the queue wait and explains this legacy-protocol response. The live wavetable test now handles a negative initial library ID. The package metadata also has a readable summary.

The hosted test matrix installs the built wheel and asserts the import comes from the environment's package directory. The real-engine test requires explicit opt-in and separate native bindings. The pull request checks record the actual runner outcomes for each revision.
