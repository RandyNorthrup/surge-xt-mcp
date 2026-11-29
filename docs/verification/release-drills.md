# Regression drills

Each drill copies the source to a disposable directory, runs one existing test, injects one defect, requires the named assertion to fail, restores the original bytes and runs the test again.

## voice-identity

Send the per-note expression to a fixed note ID. Test: `tests/test_performance_controls.py::test_unison_independent_voices_and_release_velocity`.

```console
.                                                                        [100%]
1 passed in 1.32s
F                                                                        [100%]
================================== FAILURES ===================================
_____________ test_unison_independent_voices_and_release_velocity _____________
tests\test_performance_controls.py:103: in test_unison_independent_voices_and_release_velocity
    assert (f"/ne/{parameter}", (901.0, value)) in synth.packets
E   AssertionError: assert ('/ne/pitch', (901.0, -7.0)) in [('/mnote', (60.0, 100.0, 901.0)), ('/mnote', (60.0, 100.0, 157347984.0)), ('/ne/pitch', (1.0, -7.0))]
E    +  where [('/mnote', (60.0, 100.0, 901.0)), ('/mnote', (60.0, 100.0, 157347984.0)), ('/ne/pitch', (1.0, -7.0))] = <test_performance_controls.Synth object at 0x0000020C4E1DC1D0>.packets
=========================== short test summary info ===========================
FAILED tests/test_performance_controls.py::test_unison_independent_voices_and_release_velocity
1 failed in 1.25s
.                                                                        [100%]
1 passed in 1.25s
```

## recipe-unison

Leave every oscillator at one unison voice, as the earlier recipes did. Test: `tests/test_catalog_recipes.py::test_recipe_makes_its_moves_audible`.

```console
.                                                                        [100%]
1 passed in 0.16s
F                                                                        [100%]
================================== FAILURES ===================================
_____________________ test_recipe_makes_its_moves_audible _____________________
tests\test_catalog_recipes.py:129: in test_recipe_makes_its_moves_audible
    assert _value(pad, "osc/1/param7") >= 2 and _value(pad, "osc/1/param6") > 0
E   assert (1.0 >= 2)
E    +  where 1.0 = _value(SoundRecipe(description='wide pad', title='Pad', start_category='Pads', steps=[RecipeStep(address='/param/global/activ... predictable result. Applied to another patch, the recipe keeps that patch's effects, routes and untouched controls."]), 'osc/1/param7')
=========================== short test summary info ===========================
FAILED tests/test_catalog_recipes.py::test_recipe_makes_its_moves_audible - a...
1 failed in 0.21s
.                                                                        [100%]
1 passed in 0.12s
```

## recipe-deferred-validation

Validate every recipe step against the algorithm that is active before the recipe runs. Test: `tests/test_performance_controls.py::test_recipe_checks_dependent_controls_after_the_new_algorithm`.

```console
.                                                                        [100%]
1 passed in 1.29s
F                                                                        [100%]
================================== FAILURES ===================================
________ test_recipe_checks_dependent_controls_after_the_new_algorithm ________
tests\test_performance_controls.py:658: in test_recipe_checks_dependent_controls_after_the_new_algorithm
    assert result["ok"] and result["verified"] == 2
E   assert (False)
=========================== short test summary info ===========================
FAILED tests/test_performance_controls.py::test_recipe_checks_dependent_controls_after_the_new_algorithm
1 failed in 1.38s
.                                                                        [100%]
1 passed in 1.40s
```

## reply-port-recovery

Never retry a failed reply-port bind. Test: `tests/test_osc_and_server.py::test_reply_port_recovers_when_another_process_releases_it`.

```console
.                                                                        [100%]
1 passed in 2.55s
F                                                                        [100%]
================================== FAILURES ===================================
__________ test_reply_port_recovers_when_another_process_releases_it __________
tests\test_osc_and_server.py:235: in test_reply_port_recovers_when_another_process_releases_it
    assert osc.ping().first_string() == "Factory/Test Patch"
E   AssertionError: assert None == 'Factory/Test Patch'
E    +  where None = first_string()
E    +    where first_string = QueryResult(address='/patch', replies=[OscReply(address='/error', args=('Could not bind OSC reply port 57014: [WinErro...rt. Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.',))]).first_string
E    +      where QueryResult(address='/patch', replies=[OscReply(address='/error', args=('Could not bind OSC reply port 57014: [WinErro...rt. Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.',))]) = ping()
E    +        where ping = <surge_xt_mcp.osc_client.SurgeOscClient object at 0x0000022FFFEFFD10>.ping
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_reply_port_recovers_when_another_process_releases_it
1 failed in 2.26s
.                                                                        [100%]
1 passed in 2.40s
```

## reply-port-sharing

Stop copying Surge XT's replies to the servers that share the reply port. Test: `tests/test_osc_and_server.py::test_servers_on_one_machine_share_the_reply_port`.

```console
.                                                                        [100%]
1 passed in 2.58s
F                                                                        [100%]
================================== FAILURES ===================================
______________ test_servers_on_one_machine_share_the_reply_port _______________
tests\test_osc_and_server.py:295: in test_servers_on_one_machine_share_the_reply_port
    assert osc.ping().first_string() == "Factory/Test Patch"
E   AssertionError: assert None == 'Factory/Test Patch'
E    +  where None = first_string()
E    +    where first_string = QueryResult(address='/patch', replies=[]).first_string
E    +      where QueryResult(address='/patch', replies=[]) = ping()
E    +        where ping = <surge_xt_mcp.osc_client.SurgeOscClient object at 0x000001FE0E9BF7A0>.ping
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_servers_on_one_machine_share_the_reply_port
1 failed in 3.03s
.                                                                        [100%]
1 passed in 2.50s
```

## reply-port-takeover

Never take the reply port over from an owner that is gone. Test: `tests/test_osc_and_server.py::test_guest_binds_the_port_when_the_owner_dies`.

```console
.                                                                        [100%]
1 passed in 2.16s
F                                                                        [100%]
================================== FAILURES ===================================
________________ test_guest_binds_the_port_when_the_owner_dies ________________
tests\test_osc_and_server.py:329: in test_guest_binds_the_port_when_the_owner_dies
    assert _eventually(lambda: guest.reply_mode == "direct")
E   assert False
E    +  where False = _eventually(<function test_guest_binds_the_port_when_the_owner_dies.<locals>.<lambda> at 0x0000021F108A1800>)
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_guest_binds_the_port_when_the_owner_dies
1 failed in 5.48s
.                                                                        [100%]
1 passed in 1.97s
```

## reply-port-local-only

Honor a request for copies of the replies from any machine. Test: `tests/test_osc_and_server.py::test_only_this_machine_may_ask_for_copies`.

```console
.                                                                        [100%]
1 passed in 1.45s
F                                                                        [100%]
================================== FAILURES ===================================
__________________ test_only_this_machine_may_ask_for_copies __________________
tests\test_osc_and_server.py:458: in test_only_this_machine_may_ask_for_copies
    assert osc._on_message(("192.0.2.7", 4000), "/surge-xt-mcp/relay", *ask) is None
E   AssertionError: assert ('/surge-xt-mcp/relay/ok', 6.0) is None
E    +  where ('/surge-xt-mcp/relay/ok', 6.0) = _on_message(('192.0.2.7', 4000), '/surge-xt-mcp/relay', *('127.0.0.1', 63689))
E    +    where _on_message = <surge_xt_mcp.osc_client.SurgeOscClient object at 0x000002578D3EFE90>._on_message
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_only_this_machine_may_ask_for_copies
1 failed in 1.74s
.                                                                        [100%]
1 passed in 2.19s
```

## reply-port-other-synth

Share the reply port with a server that controls a different Surge XT. Test: `tests/test_osc_and_server.py::test_reply_port_is_not_shared_between_different_synths`.

```console
.                                                                        [100%]
1 passed in 2.29s
F                                                                        [100%]
================================== FAILURES ===================================
___________ test_reply_port_is_not_shared_between_different_synths ____________
tests\test_osc_and_server.py:432: in test_reply_port_is_not_shared_between_different_synths
    assert other.reply_mode == "unavailable" and owner.reply_guests == 0
E   AssertionError: assert ('shared' == 'unavailable'
E     
E     - unavailable
E     + shared)
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_reply_port_is_not_shared_between_different_synths
1 failed in 1.72s
.                                                                        [100%]
1 passed in 1.86s
```

## repeated-readback

Report every pushed value as a change, including another server's readback. Test: `tests/test_osc_and_server.py::test_repeated_readback_is_not_reported_as_a_change`.

```console
.                                                                        [100%]
1 passed in 1.84s
F                                                                        [100%]
================================== FAILURES ===================================
_____________ test_repeated_readback_is_not_reported_as_a_change ______________
tests\test_osc_and_server.py:508: in test_repeated_readback_is_not_reported_as_a_change
    assert [event["args"][0] for event in events] == [
E   AssertionError: assert [0.5, 0.5, 0....y/Again', ...] == [0.5, 0.7, 0....actory/Again']
E     
E     At index 1 diff: 0.5 != 0.7
E     Left contains 2 more items, first extra item: 'Factory/Again'
E     Use -v to get more diff
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_repeated_readback_is_not_reported_as_a_change
1 failed in 1.31s
.                                                                        [100%]
1 passed in 1.71s
```

## silent-owner

Report a guest as connected while no server answers on the reply port. Test: `tests/test_osc_and_server.py::test_guest_keeps_listening_while_the_owner_is_silent`.

```console
.                                                                        [100%]
1 passed in 2.27s
F                                                                        [100%]
================================== FAILURES ===================================
____________ test_guest_keeps_listening_while_the_owner_is_silent _____________
tests\test_osc_and_server.py:367: in test_guest_keeps_listening_while_the_owner_is_silent
    assert _eventually(lambda: guest.reply_mode == "unavailable")
E   assert False
E    +  where False = _eventually(<function test_guest_keeps_listening_while_the_owner_is_silent.<locals>.<lambda> at 0x00000230C001C0E0>)
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_guest_keeps_listening_while_the_owner_is_silent
1 failed in 5.63s
.                                                                        [100%]
1 passed in 3.25s
```

## dump-readback

Let a full parameter dump absorb a changed value without reporting it. Test: `tests/test_osc_and_server.py::test_repeated_readback_is_not_reported_as_a_change`.

```console
.                                                                        [100%]
1 passed in 1.96s
F                                                                        [100%]
================================== FAILURES ===================================
_____________ test_repeated_readback_is_not_reported_as_a_change ______________
tests\test_osc_and_server.py:528: in test_repeated_readback_is_not_reported_as_a_change
    assert [(event["source"], event["args"][1]) for event in dumped["events"]] == [
E   AssertionError: assert [] == [('readback', 'Macro')]
E     
E     Right contains one more item: ('readback', 'Macro')
E     Use -v to get more diff
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_repeated_readback_is_not_reported_as_a_change
1 failed in 3.45s
.                                                                        [100%]
1 passed in 2.55s
```

## ipv4-listen-host

Try to listen on an IPv6 address, which Surge XT never sends to. Test: `tests/test_osc_and_server.py::test_listen_host_must_be_ipv4`.

```console
.                                                                        [100%]
1 passed in 1.46s
F                                                                        [100%]
================================== FAILURES ===================================
________________________ test_listen_host_must_be_ipv4 ________________________
tests\test_osc_and_server.py:390: in test_listen_host_must_be_ipv4
    assert "IPv4" in str(osc.listen_error) and "'::1'" in str(osc.listen_error)
E   AssertionError: assert ('IPv4' in 'Could not bind OSC reply port 50293: [Errno 11001] getaddrinfo failed. Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.')
E    +  where 'Could not bind OSC reply port 50293: [Errno 11001] getaddrinfo failed. Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.' = str('Could not bind OSC reply port 50293: [Errno 11001] getaddrinfo failed. Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.')
E    +    where 'Could not bind OSC reply port 50293: [Errno 11001] getaddrinfo failed. Free the port or configure SURGE_OSC_LISTEN_HOST and SURGE_OSC_RECV_PORT. The bind is retried on later calls.' = <surge_xt_mcp.osc_client.SurgeOscClient object at 0x0000023AF951D2E0>.listen_error
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_listen_host_must_be_ipv4 - Assertio...
1 failed in 1.62s
.                                                                        [100%]
1 passed in 1.53s
```

## closed-port-reset

Leave the listener exposed to Windows connection resets after a send to a closed port. Test: `tests/test_osc_and_server.py::test_send_to_a_closed_port_does_not_fail_the_next_receive`.

```console
.                                                                        [100%]
1 passed in 1.81s
F                                                                        [100%]
================================== FAILURES ===================================
__________ test_send_to_a_closed_port_does_not_fail_the_next_receive __________
tests\test_osc_and_server.py:415: in test_send_to_a_closed_port_does_not_fail_the_next_receive
    assert receives_after_dead_send(ours.socket)
E   AssertionError: assert False
E    +  where False = <function test_send_to_a_closed_port_does_not_fail_the_next_receive.<locals>.receives_after_dead_send at 0x000001E10737E3E0>(<socket.socket fd=444, family=2, type=2, proto=0, laddr=('127.0.0.1', 56472)>)
E    +    where <socket.socket fd=444, family=2, type=2, proto=0, laddr=('127.0.0.1', 56472)> = <surge_xt_mcp.osc_client._ReplyServer object at 0x000001E1072BFB90>.socket
=========================== short test summary info ===========================
FAILED tests/test_osc_and_server.py::test_send_to_a_closed_port_does_not_fail_the_next_receive
1 failed in 1.71s
.                                                                        [100%]
1 passed in 2.14s
```

## pypi-description-links

Stop rewriting relative Markdown links in the package description. Test: `tests/test_docs.py::test_package_description_works_outside_the_repository`.

```console
.                                                                        [100%]
1 passed in 1.21s
F                                                                        [100%]
================================== FAILURES ===================================
____________ test_package_description_works_outside_the_repository ____________
tests\test_docs.py:120: in test_package_description_works_outside_the_repository
    assert not re.findall(r"\]\((?!https?://|#)[^)]+\)", description)
E   assert not ['](examples/claude_desktop_config.json)', '](examples/cursor_mcp.json)', '](examples/vscode_mcp.json)', '](docs/OSC.md#real-units-behind-normalized-values)', '](.env.example)', '](tests/build-surge-xt-cli.sh)', ...]
E    +  where ['](examples/claude_desktop_config.json)', '](examples/cursor_mcp.json)', '](examples/vscode_mcp.json)', '](docs/OSC.md#real-units-behind-normalized-values)', '](.env.example)', '](tests/build-surge-xt-cli.sh)', ...] = <function findall at 0x00000213B9C63BA0>('\\]\\((?!https?://|#)[^)]+\\)', '<p align="center">\n  <img src="https://raw.githubusercontent.com/RandyNorthrup/surge-xt-mcp/v0.2.1/assets/banner.svg...ributes no Surge XT code. It is not affiliated with the Surge Synth Team. [Notice](NOTICE) · [Security](SECURITY.md)\n')
E    +    where <function findall at 0x00000213B9C63BA0> = re.findall
=========================== short test summary info ===========================
FAILED tests/test_docs.py::test_package_description_works_outside_the_repository
1 failed in 1.48s
.                                                                        [100%]
1 passed in 1.08s
```
