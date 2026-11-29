# 0.2.1 release verification

Checked on November 29, 2026, on the tree that became 0.2.1. Publishing to PyPI has its own record: [PyPI publishing verification](pypi-publishing.md). Earlier record: [0.2.0 release verification](release-0.2.0.md).

## What changed and why it was checked

- **Several servers share the reply port.** Surge XT sends replies to one UDP port. Until now the first server to start could read the synth, and every other MCP client's server could only send. The first server now copies each reply to the others on the same machine, and one of them takes the port over when the owner is gone. [How it works](../OSC.md#one-reply-port-several-servers)
- **The synth tests have a player that stays up.** The command-line player in the Surge XT 1.3.4 release runs OSC notes on two threads at once and ends with an access violation. `tests/build-surge-xt-cli.sh` builds the same source with the upstream fix, and the tests use that build on Windows and in the hosted macOS job.
- **Review fixes.** Recipe wording, `describe_patch` completeness, `patch_info` input handling and the publishing job, as listed in the [changelog](../../CHANGELOG.md).

## Results

| Check | Result |
| --- | --- |
| Windows, Python 3.12.14, installed 0.2.1 wheel, fixed Surge XT 1.3.4 player, real surgepy | 169 passed, 1 skipped. The skipped test measures audio in an isolated JACK graph on Linux. |
| Synth tests, five runs in a row on the fixed player | 5 of 5 passed, 287 to 390 seconds each. With the released player, runs had lost the synth at random. |
| Released and fixed player under the same note traffic | The released player ended with an access violation (0xC0000005) in round 4. The fixed player answered through 2,500 rounds, about 12,500 notes with controllers and queries, over 549 seconds. |
| Owner of the reply port killed, three guest processes querying | 15 rounds on the final code. Each time exactly one guest bound the port and the other two joined it. All three answered again within 1.5 seconds. |
| Two MCP clients, each with its own server process | The second server reported `reply_port_mode` `shared`, read the patch and a parameter, and reported `direct` after the first client left. Run against a controlled UDP peer in the default suite and against the fixed player in the synth tests. |
| Windows, Python 3.11.16, 3.12.14, 3.13.16 and 3.14.10, no synth | 165 passed and 5 opt-in synth tests skipped on each. |
| Player build | The script built the player on hosted macOS 26.7 runners with Xcode 26.6 in four to nine minutes, and on Windows 11 with the Visual Studio 18 build tools in eight minutes. Both report version `1.3.HEAD.f7b97c6`, the 1.3.4 commit. The Windows build then answered through 600 rounds of the stress script. |
| macOS, CoreAudio, fixed Surge XT 1.3.4 player | The hosted job built the player, saved it for later runs, and passed the registered-tool workflow, the shared-port check, the parameter sweep and the recipe families: 4 passed in 7 minutes. [Checks of the release pull request](https://github.com/RandyNorthrup/surge-xt-mcp/pull/5/checks) |
| Static and supply chain | Ruff lint, Ruff format, strict mypy and actionlint passed. `pip-audit` found no known vulnerabilities in the locked runtime requirements. `gitleaks` found no secret in the history. CodeQL ran 172 Python and 27 workflow rules from the security and quality suites on the pull request and reported nothing. |
| Regression sensitivity | Fifteen injected defects each failed the test that guards them, and each restored file passed again. Eleven of them cover this release: copying, takeover, the silent owner, the local-only rule, the other-synth refusal, the repeat filter, dump readback, the latest answer, the IPv4 check, the closed-port reset on Windows and the package description. [Drill transcript](release-drills.md) |

## How the player fault was found

A stress script sent the message sequence of the synth tests to a private player. Runs that only queried the synth never failed. Every run that played notes ended within tens of notes, whatever the note IDs, patch, audio device or buffer size. The 1.3.4 source explains it: `OpenSoundControl::oscMessageReceived` drains the note queue on the network thread whenever `audio_processing_active` is false, and the player's audio callback never sets it, while the standalone application and the plug-ins do in `processBlock`. Upstream commit `7b9c7136` sets the flag in the player ([issue 7779](https://github.com/surge-synthesizer/surge/issues/7779)). The script applies exactly that commit to the 1.3.4 commit, both named by hash.

## Independent review

Grok CLI read the change with read-only tools, raised ten points, and raised three more on a second reading of the reworked code. Each was checked against the code, by measurement or on the hosted runner before anything was changed.

| Point | Outcome |
| --- | --- |
| Sending on the listening socket makes Windows fail later calls | Measured on Windows 11: sends never failed and no copy was lost, but each datagram sent to a closed port failed one later receive. The listener now switches that report off, and only an expired request drops a guest. |
| An IPv6 reply address could join as a guest and never hear the synth | Surge XT sends OSC over IPv4. The reply address must now be IPv4, and another value is reported at once. |
| A full parameter dump replaced the remembered value without reporting the change | A dump now reports a changed value as a readback event. |
| Two late answers made a healthy guest close its socket | A guest now keeps its socket until it has bound the port, reports the gap and rejoins by itself. A goodbye also ends a pending request at once. |
| A 1.3.0 text reply and a pushed text value compared as different | Both are reduced to the same form before comparison. |
| The guest list was read without a lock | Every access now holds one lock. |
| Any program on the machine can ask for copies | Kept, and stated in the [security policy](../../SECURITY.md). OSC has no authentication, and such a program can already drive the synth. Requests from other machines are ignored. |
| Three statements in the OSC reference went further than the code | Reworded to what the code does. |
| `head -1` under `pipefail` could end a script that had its answer | The scripts no longer close a pipe early. |
| The cache steps need extra token permissions | Did not hold. The hosted job restored, built and saved the player with the read-only token. |
| Second reading: a read could return an older answer that another server's query drew for the same control | A read now returns the latest answer for its address, and every answer counts as a reading for the change feed. |
| Second reading: macOS `find` lacks `-quit` | Did not hold. The hosted macOS job ran the script to its last line. |
| Second reading: the reference said every live tool fails while the owner is silent | Only reads need the reply port. The reference now says so. |

## Repeat the checks

```console
uv sync --locked --extra dev --extra render
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
bash tests/build-surge-xt-cli.sh build/surge-xt
```

For the synth tests, start the built player on its own OSC ports and follow [Contributing](../../CONTRIBUTING.md#test-against-a-real-synth).
