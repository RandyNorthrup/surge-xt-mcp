# Note identity regression drill

Two voices hold the same MIDI pitch. The test independently targets and releases one voice. A fixed ID in a disposable source copy failed the existing packet assertion. Restoration reproduced the original bytes.

```console
.                                                                        [100%]
1 passed in 0.53s
F                                                                        [100%]
================================== FAILURES ===================================
_____________ test_unison_independent_voices_and_release_velocity _____________
tests\test_performance_controls.py:103: in test_unison_independent_voices_and_release_velocity
    assert (f"/ne/{parameter}", (901.0, value)) in synth.packets
E   AssertionError: assert ('/ne/pitch', (901.0, -7.0)) in [('/mnote', (60.0, 100.0, 901.0)), ('/mnote', (60.0, 100.0, 232064224.0)), ('/ne/pitch', (1.0, -7.0))]
E    +  where [('/mnote', (60.0, 100.0, 901.0)), ('/mnote', (60.0, 100.0, 232064224.0)), ('/ne/pitch', (1.0, -7.0))] = <test_performance_controls.Synth object at 0x000001990191E840>.packets
=========================== short test summary info ===========================
FAILED tests/test_performance_controls.py::test_unison_independent_voices_and_release_velocity
1 failed in 0.58s
.                                                                        [100%]
1 passed in 0.54s
```
