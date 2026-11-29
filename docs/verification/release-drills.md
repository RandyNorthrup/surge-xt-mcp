# Regression drills

Each drill copies the source to a disposable directory, runs one existing test, injects one defect, requires the named assertion to fail, restores the original bytes and runs the test again.

## voice-identity

Send the per-note expression to a fixed note ID. Test: `tests/test_performance_controls.py::test_unison_independent_voices_and_release_velocity`.

```console
.                                                                        [100%]
1 passed in 1.34s
F                                                                        [100%]
================================== FAILURES ===================================
_____________ test_unison_independent_voices_and_release_velocity _____________
tests\test_performance_controls.py:103: in test_unison_independent_voices_and_release_velocity
    assert (f"/ne/{parameter}", (901.0, value)) in synth.packets
E   AssertionError: assert ('/ne/pitch', (901.0, -7.0)) in [('/mnote', (60.0, 100.0, 901.0)), ('/mnote', (60.0, 100.0, 265050208.0)), ('/ne/pitch', (1.0, -7.0))]
E    +  where [('/mnote', (60.0, 100.0, 901.0)), ('/mnote', (60.0, 100.0, 265050208.0)), ('/ne/pitch', (1.0, -7.0))] = <test_performance_controls.Synth object at 0x000001B1C8659EB0>.packets
=========================== short test summary info ===========================
FAILED tests/test_performance_controls.py::test_unison_independent_voices_and_release_velocity
1 failed in 1.85s
.                                                                        [100%]
1 passed in 1.44s
```

## recipe-unison

Leave every oscillator at one unison voice, as the earlier recipes did. Test: `tests/test_catalog_recipes.py::test_recipe_makes_its_moves_audible`.

```console
.                                                                        [100%]
1 passed in 0.15s
F                                                                        [100%]
================================== FAILURES ===================================
_____________________ test_recipe_makes_its_moves_audible _____________________
tests\test_catalog_recipes.py:129: in test_recipe_makes_its_moves_audible
    assert _value(pad, "osc/1/param7") >= 2 and _value(pad, "osc/1/param6") > 0
E   assert (1.0 >= 2)
E    +  where 1.0 = _value(SoundRecipe(description='wide pad', title='Pad', start_category='Pads', steps=[RecipeStep(address='/param/global/activ... predictable result. Applied to another patch, the recipe keeps that patch's effects, routes and untouched controls."]), 'osc/1/param7')
=========================== short test summary info ===========================
FAILED tests/test_catalog_recipes.py::test_recipe_makes_its_moves_audible - a...
1 failed in 0.29s
.                                                                        [100%]
1 passed in 0.16s
```

## recipe-deferred-validation

Validate every recipe step against the algorithm that is active before the recipe runs. Test: `tests/test_performance_controls.py::test_recipe_checks_dependent_controls_after_the_new_algorithm`.

```console
.                                                                        [100%]
1 passed in 1.70s
F                                                                        [100%]
================================== FAILURES ===================================
________ test_recipe_checks_dependent_controls_after_the_new_algorithm ________
tests\test_performance_controls.py:658: in test_recipe_checks_dependent_controls_after_the_new_algorithm
    assert result["ok"] and result["verified"] == 2
E   assert (False)
=========================== short test summary info ===========================
FAILED tests/test_performance_controls.py::test_recipe_checks_dependent_controls_after_the_new_algorithm
1 failed in 1.77s
.                                                                        [100%]
1 passed in 2.01s
```

## reply-port-recovery

Never retry a failed reply-port bind. Test: `tests/test_osc_and_server.py::test_reply_port_recovers_when_another_process_releases_it`.

```console
.                                                                        [100%]
1 passed in 1.84s
F                                                                        [100%]
================================== FAILURES ===================================
__________ test_reply_port_recovers_when_another_process_releases_it __________
tests\test_osc_and_server.py:232: in test_reply_port_recovers_when_another_process_releases_it
    assert osc.ping().first_string() == "Factory/Test Patch"
E   AssertionError: assert None == 'Factory/Test Patch'
E    +  where None = first_string()
E    +    where first_string = QueryResult(address='/patch', replies=[OscReply(address='/error', args=('Could not bind OSC reply port 49999: [WinErro...p). Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.',))]).first_string
E    +      where QueryResult(address='/patch', replies=[OscReply(address='/error', args=('Could not bind OSC reply port 49999: [WinErro...p). Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.',))]) = ping()
E    +        where ping = <surge_xt_mcp.osc_client.SurgeOscClient object at 0x000001395629AEA0>.ping
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_reply_port_recovers_when_another_process_releases_it
1 failed in 2.02s
.                                                                        [100%]
1 passed in 2.11s
```

## pypi-description-links

Stop rewriting relative Markdown links in the package description. Test: `tests/test_docs.py::test_package_description_works_outside_the_repository`.

```console
.                                                                        [100%]
1 passed in 1.43s
F                                                                        [100%]
================================== FAILURES ===================================
____________ test_package_description_works_outside_the_repository ____________
tests\test_docs.py:120: in test_package_description_works_outside_the_repository
    assert not re.findall(r"\]\((?!https?://|#)[^)]+\)", description)
E   assert not ['](examples/claude_desktop_config.json)', '](examples/cursor_mcp.json)', '](examples/vscode_mcp.json)', '](docs/OSC.md#real-units-behind-normalized-values)', '](.env.example)', '](docs/OSC.md#setup)', ...]
E    +  where ['](examples/claude_desktop_config.json)', '](examples/cursor_mcp.json)', '](examples/vscode_mcp.json)', '](docs/OSC.md#real-units-behind-normalized-values)', '](.env.example)', '](docs/OSC.md#setup)', ...] = <function findall at 0x00000220CBDC3BA0>('\\]\\((?!https?://|#)[^)]+\\)', '<p align="center">\n  <img src="https://raw.githubusercontent.com/RandyNorthrup/surge-xt-mcp/v0.2.1/assets/banner.svg...ributes no Surge XT code. It is not affiliated with the Surge Synth Team. [Notice](NOTICE) · [Security](SECURITY.md)\n')
E    +    where <function findall at 0x00000220CBDC3BA0> = re.findall
=========================== short test summary info ===========================
FAILED tests/test_docs.py::test_package_description_works_outside_the_repository
1 failed in 1.52s
.                                                                        [100%]
1 passed in 1.82s
```
