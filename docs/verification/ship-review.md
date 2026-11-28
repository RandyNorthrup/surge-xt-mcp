# 0.2.0 release review

## What the song exercised

The Night Relay capture contains 147 calls covering all 38 registered MCP tools on Surge XT 1.3.4. It used real OSC and rendered 78 stereo clips. The score, sequencing and mastering ran outside the MCP server. The capture exercised two deliberate rejection cases. [Song evidence](night-relay.md)

An independent Windows test installed the RC1 wheel whose SHA-256 is `e3f7eb343120512550f602496ac88d03d3524da89e254ba08c6453e5bbba6148`. The audit compared all nine packaged Python files to the checkout. With an isolated official 1.3.4 CLI synth on Init Saw, the client paged through 774 live addresses and queried each individually over MCP. All 774 returned finite values matching the bulk read within 0.001. All 127 distinct addresses represented by the curated catalog were present. The client also read both resources and requested both prompts. This measures one patch's readable surface. The write tests sample parameter types, effects, modulation and performance controls.

## Where coverage ends

| Area | Evidence and boundary |
| --- | --- |
| Protocol versions | The official 1.3.0 source rejects `/q/patch` and returns strings for parameter queries. The 1.3.4 protocol returns typed values. Use 1.3.4 for the verified live workflow. The legacy diagnostic regression uses the upstream response. |
| Advanced performance | The server has channel pitch bend, channel/polyphonic pressure and timed note auditions. Surge also has addressed per-note expression for pitch, pan, volume, pressure and timbre. The MCP server does not expose that interface. |
| Other OSC operations | Category stepping, setting the default tuning directories and writing parameter-specific deform modes remain outside the tool set. An absolute patch or tuning path and parameter option inspection cover related user workflows. |
| Music hosts and clients | Desktop/plugin-host operation in an actual DAW and product-specific client setups need separate acceptance evidence. Current protocol tests drive SDK clients over stdio and Streamable HTTP. |
| Native audio | Windows native rendering was verified with separately built surgepy. The universal Python wheel leaves surgepy optional. CI's portable suite exercises the unavailable-renderer path. |
| Assurance | UDP delivery has no performance acknowledgment. Local audio measurements verify native renders. The project has no basis for promising that every live instrument configuration or every Surge UI operation has been exercised. |

[Upstream 1.3.0 query dispatcher](https://github.com/surge-synthesizer/surge/blob/release_xt_1.3.0/src/surge-xt/osc/OpenSoundControl.cpp) · [Upstream 1.3.4 OSC dispatcher](https://github.com/surge-synthesizer/surge/blob/release_xt_1.3.4/src/surge-xt/osc/OpenSoundControl.cpp)

## Corrections for RC2

Two regression tests failed on the initial candidate. An OSC query could wait behind another request and then send after consuming its entire timeout. The second test received the exact legacy patch-query rejection and found no actionable version guidance. RC2 bounds the queue wait and explains this legacy-protocol response. The live wavetable test now handles a negative initial library ID. The package metadata also has a readable summary.

The hosted test matrix installs the built wheel and asserts the import comes from the environment's package directory. The real-engine test requires explicit opt-in and separate native bindings. The pull request checks record the actual runner outcomes for each revision.
