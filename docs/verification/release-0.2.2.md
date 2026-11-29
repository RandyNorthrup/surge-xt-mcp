# 0.2.2 release verification

Checked on November 29, 2026, on the tree that became 0.2.2. Earlier record: [0.2.1 release verification](release-0.2.1.md).

## What changed and why

- **Handover of the reply port.** The CI run of the 0.2.1 merge commit failed once on macOS: after the owner of the reply port closed, a guest's first read got no answer. The guest still reported `shared` while it waited for the new owner to confirm its request, and an answer that reached the new owner first was not copied. A guest is now ready only when it owns the port or its owner has confirmed the request. Until then `reply_port_mode` is `unavailable` and a read waits within its timeout, or returns a reason. The pull request's first CI run showed a second way in: a read sent just before the goodbye arrived is answered to a port nobody holds yet. A read that had no answer when the port changed hands is now sent again.
- **CodeQL notes on main.** A module-level section list was read only from another module, and a test imported `json` twice. The list is now a function with a test, and the import is gone.

## Results

| Check | Result |
| --- | --- |
| Windows, Python 3.12.14, installed 0.2.2 wheel, fixed Surge XT 1.3.4 player, real surgepy | 172 passed, 1 skipped. The skipped test measures audio in an isolated JACK graph on Linux. |
| Shared-port tests on Linux (WSL, Arch, Python 3.11), pinned to one CPU core like a hosted runner | Before the resend: 14 of 25 runs failed at the first read after the owner closed, the CI failure. With it: 25 of 25 passed. |
| Shared-port tests on Windows | 20 of 20 runs passed. |
| Owner of the reply port killed, three guest processes querying | 15 rounds. Each time one guest bound the port and the other two joined it. All three answered again within 1.25 seconds. |
| Windows, Python 3.11, 3.12, 3.13 and 3.14, no synth | 168 passed and 5 opt-in synth tests skipped on each. |
| Static | Ruff lint, Ruff format, strict mypy and actionlint passed. |
| Regression sensitivity | Seventeen injected defects each failed the test that guards them, and each restored file passed again. The two new drills remove the wait during a handover and the resend after one. [Drill transcript](release-drills.md) |
