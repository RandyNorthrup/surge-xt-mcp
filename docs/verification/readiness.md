# Production workflow review

Baseline b4d602f, clean working tree, 15 tests passing. Windows standalone Surge XT 1.3.4 returned the Init Saw patch, standard SCL/KBM labels and 2,654 OSC messages for a parameter dump. Modulation dumps can be silent for an empty patch. Surge UDP has no transaction IDs, packet counts or audio acknowledgments.

Extend the existing OSC client for bounded, correlated readback. Reuse the catalog, server, render bridge and patch scanner. Expose discovery, FX, modulation inspection, performance, tuning and wavetable operations through the existing transports. Validate edits before dispatch, compare fresh patch save evidence and keep offline workflows available. Real synth tests must isolate user patch state and report actual coverage. Public distribution remains a separate milestone.

Packaging review found that python-osc 1.9.0 lacks the close method and dispatcher timing option used by the collector. Set the dependency floor to the tested 1.10.3 and identify the expanded wheel as 0.2.0rc1. Exercise installed-wheel tools over stdio and HTTP, compare readback for exact discrete values and account for the synth's macro smoothing. Use separate native and OSC processes for the rendering and live tests.

HTTP setup review found the SDK host checks were initialized for loopback even when a different bind address was selected. Bind and advertised hostnames must reach the same MCP transport with host validation enabled. The SDK minimum now matches the tested 1.30.0 API.

## Instrument controls

Compared the installed 1.3.4 OSC dispatcher, note-ID conversion, GUI deform menus, and tuning loader with the current server. The existing patch, parameter, modulation and tuning paths can be extended. New performance state owns only notes started by this process and must release them on stop, cancellation or shutdown. Folder changes have no OSC readback; a subsequent relative tuning load can verify their effect. Deform choices depend on the active control type.

The implementation also needs source-backed text decoding and fresh patch notifications for older OSC peers, coherent capture/restore of raw option addresses, and safe publication of native user-folder saves. The standard-tuning operation uses a real SCL and KBM pair. An isolated JACK graph can measure voice output directly, and a saved Ardour session can test plug-in state persistence.

The standard CLI can accept external edits without an unsolicited notification. The change feed needs a bounded history, per-client cursor, cancellation and an exact-address readback option. Preserve the distinction between push and readback. The final native work also exercises both ungating and hard silence, and the documented concert-tuning prerequisite for absolute-frequency notes.

## 0.2.0 release readiness

Reviewed on 2026-11-29 from commit 3b30c36 with a clean tree. Baseline: 112 tests passed and 3 opt-in synth tests were skipped; Ruff and strict mypy were clean. The upstream 1.3.4 OSC specification lists nine command families, and each already maps to a tool, so the remaining gaps are in how results reach a user.

A disposable Surge XT 1.3.4 CLI on private ports loaded Init Saw and returned 774 parameters with their `/doc` ranges. That dump showed why earlier recipes were weak. The template's filter is off, oscillators 2 and 3 are muted and each oscillator has one unison voice, so cutoff, second-oscillator and detune steps changed nothing audible. Normalized values had been chosen without the ranges behind them: 0.25 on cutoff is 90 Hz, and 0.7 on width is 40 %, narrower than the default. Keyword matching used substrings, so "deep" selected keys and "subtle" selected bass.

The requirement is that a described sound arrives as described and that a client can explain any patch in one call. Acceptance needs both a behavior check on the real engine and a drill that removes unison voices from a recipe. The oscillator and effect controls change name, kind and range with their type, so a recipe that selects a type and then sets its numbered controls cannot be validated in one pass. Validation of those controls waits for the engine to confirm the type. A step rejected at that point reports what was already applied.

Other findings carried into the same task. A second MCP client's server could not bind the OSC reply port and never recovered. Clients received no tool titles or read-only hints, and the handshake reported the SDK version. `set_effect` rejected four names that `list_effects` reported. Patch search ignored the third-party pack folder, and patch files' author and comment were not readable offline.

Scope stays inside the documented OSC interface and the existing modules. The MCP SDK remains on version 1, because version 2 removes the FastMCP import. PyPI publication stays an owner account action. Existing tool names and result fields are preserved. `apply_recipe` gains an optional argument, and recipe values change.

Terms: a recipe step is one `/param` write, a route is one modulation source and target, a pack is the top folder of a nested patch library. No rule in `AGENTS.md` conflicts with the work.

## PyPI publishing

Reviewed on 2026-11-29 from main at 98e66bd, after the owner approved publishing to PyPI. The name `surge-xt-mcp` was unclaimed on PyPI.

The release must reach PyPI without a stored credential, so the job uses PyPI trusted publishing: the owner registers this repository's `release.yml` and the `pypi` environment on PyPI, and the job presents a short-lived OIDC token. Only that job gets `id-token: write`. It runs no project code. It downloads the files of the GitHub Release, checks them against `SHA256SUMS.txt` and uploads those same files, so PyPI and GitHub can never carry different builds of one version. A manual run publishes an existing release, which is also how a failed upload is retried. Files PyPI already has are skipped.

PyPI shows the README outside the repository. Its two images and nine relative links would break there, and a version already uploaded cannot be replaced. The package description is therefore generated from the README with those paths rewritten to the matching release tag. The README in the repository stays relative so that it renders per branch. `twine check` guards the rendering in CI and in the release job, and a test reads the installed package's description.

The README may only show commands that were run. `uvx surge-xt-mcp` cannot be run before the package exists, so the existing 0.2.0 release is published first through the manual path, the short commands are then verified against PyPI, and 0.2.1 carries the documentation that uses them. Statistics services had not listed the package on the first day, so the downloads badge keeps counting GitHub release downloads for now.

## Shared reply port and a reliable synth fixture

Reviewed on 2026-11-29 from `release/pypi-publishing` at fe6cb07 with the review fixes for 0.2.1 in the working tree, after the owner ruled that a known problem is to be fixed at its cause instead of being written down.

Two written-down problems remained. The first was in the product. Surge XT sends replies to one UDP port, and the brief recorded "one server per synth" as a decision: a second server reported the conflict and waited. Each MCP client starts its own server, so on a machine with several clients only the first one could read the synth. `surge_status` in this session showed exactly that state on the owner's machine. The requirement is that every server on one machine reads and follows the synth without configuration. The first server keeps the port and copies each datagram from Surge XT to the servers that ask. A full broker that also routes queries was considered and set aside: replies carry no transaction ID in either design, and copying needs no request state in the owner.

Failure behavior was fixed before the code. An owner that closes says so and a guest binds the port. A killed owner is found at the next renewal or after an unanswered query. A program that is not this server answers nothing, and the existing error and retry apply. A request from another machine is ignored, and a request for a different Surge XT is refused with the reason. A guest that stops renewing is dropped. Because every server now hears the answers to the others' queries, the change feed must stop reporting a pushed value that repeats the last one seen, or one client's reads would look like changes to another.

The second problem was in the tests. The synth process sometimes ended during a live run, and the cause had been recorded as unresolved. A stress script reproduced the exit as an access violation within tens of notes, and never without notes. The 1.3.4 source shows why: the command-line player never sets `audio_processing_active`, so the OSC thread also drains the note queue while the audio thread does. Upstream fixed this after the release. Upstream's nightly release had no files to download, and a second standalone instance would share its settings file with the owner's running synth. The fixture is therefore built from the 1.3.4 commit with that one upstream commit applied, both named by hash, by a script that the CI job and a contributor run alike.

Acceptance for both is one criterion, AC-SHARE, checked on a controlled UDP peer, on two real server processes, and on the fixed player, with drills that remove the copying, the takeover, the local-only rule, the other-synth refusal and the repeat filter. Existing tool names and result fields are kept; `surge_status` gains two fields. Terms: the owner holds the reply port, a guest receives copies, and a request lasts six seconds unless renewed. No rule in `AGENTS.md` conflicts with the work.

## 0.2.2 handover fix

Reviewed on 2026-11-29 from main at 8cb0c42, after the CI run of the 0.2.1 merge commit failed once on macOS and the owner pointed at CodeQL results on main.

The failed assertion was a guest's first read after the owner closed. When an owner says goodbye, one guest binds the port and the other asks the new owner for copies. Until that request is confirmed, the second guest still reported `shared` and sent reads, so an answer that reached the new owner first was not copied and was lost. Waiting longer in the test would only hide this. The requirement: a guest is ready only when it owns the port or its owner has confirmed the request, `reply_port_mode` says `unavailable` until then, and a read waits for readiness within its own timeout and otherwise returns a reason.

CodeQL on main reported two notes the pull request scans had not shown, because they concern unchanged code: a module-level section list read only from another module, and a repeated import in a test. Both are fixed at the source, and the section list gains a test.

Acceptance stays AC-SHARE with one more drill, which removes the wait. The version becomes 0.2.2 because 0.2.1 is already published.

The first CI run of that change failed the same assertion on Linux and macOS. A read can leave before the goodbye arrives, so the guest cannot know the port is changing hands, and the answer goes to a port nobody holds yet. The requirement grows: a read that had no answer when the port changed hands is sent again within its timeout. One-core Linux runs reproduce the failure, and they are the check.
