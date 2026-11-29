# 0.2.2 release verification

Checked on November 29, 2026, on the tree that became 0.2.2. Earlier record: [0.2.1 release verification](release-0.2.1.md).

## What changed and why

- **Handover of the reply port.** The CI run of the 0.2.1 merge commit failed once on macOS: after the owner of the reply port closed, a guest's first read got no answer. The guest still reported `shared` while it waited for the new owner to confirm its request, and an answer that reached the new owner first was not copied. A guest is now ready only when it owns the port or its owner has confirmed the request. Until then `reply_port_mode` is `unavailable` and a read waits within its timeout, or returns a reason.
- **CodeQL notes on main.** A module-level section list was read only from another module, and a test imported `json` twice. The list is now a function with a test, and the import is gone.

## Results

| Check | Result |
| --- | --- |
| Windows, Python 3.12.14, installed 0.2.2 wheel, fixed Surge XT 1.3.4 player, real surgepy | 171 passed, 1 skipped. The skipped test measures audio in an isolated JACK graph on Linux. |
| Shared-port tests, forty runs in a row | 40 of 40 passed. |
| Owner of the reply port killed, three guest processes querying | 15 rounds. Each time one guest bound the port and the other two joined it. All three answered again within 1.5 seconds. |
| Windows, Python 3.11, 3.12, 3.13 and 3.14, no synth | 167 passed and 5 opt-in synth tests skipped on each. |
| Static | Ruff lint, Ruff format, strict mypy and actionlint passed. |
| Regression sensitivity | Sixteen injected defects each failed the test that guards them, and each restored file passed again. The new drill sends a read during a handover without waiting and loses the answer. [Drill transcript](release-drills.md) |
