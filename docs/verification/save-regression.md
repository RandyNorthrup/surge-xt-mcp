# Stale FXP regression drill

Ran the same pytest case against a disposable source copy before mutation, with freshness checking removed, and after byte-for-byte restoration. The OSC destination had no answering synth and the target already contained a complete FXP.

## Baseline

```console
.                                                                        [100%]
1 passed in 2.95s
```

## Mutation

```console
F                                                                        [100%]
================================== FAILURES ===================================
___________________ test_disconnected_reads_and_stale_saves ___________________
tests\test_osc_and_server.py:245: in test_disconnected_reads_and_stale_saves
    assert not server.save_patch(str(target), user=False, overwrite=True)["saved"]
E   assert not True
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_disconnected_reads_and_stale_saves
1 failed in 2.79s
```

## Restored

```console
.                                                                        [100%]
1 passed in 2.64s
```

## Final HTTP configuration retest

Repeated the same mutation on the final code. Original and restored SHA-256: `60b4a1790c4a8e532cc59762d1b299fed00ca61030fdedc066ee06feeb8b96f9`.

```console
.                                                                        [100%]
1 passed in 2.83s
F                                                                        [100%]
================================== FAILURES ===================================
___________________ test_disconnected_reads_and_stale_saves ___________________
tests\test_osc_and_server.py:245: in test_disconnected_reads_and_stale_saves
    assert not server.save_patch(str(target), user=False, overwrite=True)["saved"]
E   assert not True
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_disconnected_reads_and_stale_saves
1 failed in 2.54s
.                                                                        [100%]
1 passed in 2.31s
```
