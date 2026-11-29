# Lost tuning readback regression drill

Dropped the first post-write reply in a controlled peer. Repeated the same test on original code, a disposable copy that aborted on that missing packet, and restored code. The test requires three reads and exactly one tuning change.

```console
.                                                                        [100%]
1 passed in 0.56s
F                                                                        [100%]
================================== FAILURES ===================================
______________________ test_tuning_retries_only_readback ______________________
tests\test_osc_and_server.py:375: in test_tuning_retries_only_readback
    assert server.load_tuning(str(path))["verified"]
E   assert False
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_tuning_retries_only_readback - asse...
1 failed in 0.74s
.                                                                        [100%]
1 passed in 0.57s
```
