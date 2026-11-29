"""Catalog and recipe behavior, including negative cases."""

import pytest

from surge_xt_mcp import catalog, recipes


def test_resolve_friendly_and_raw() -> None:
    assert catalog.resolve_address("filter1_cutoff") == "/param/a/filter/1/cutoff"
    assert catalog.resolve_address("osc_pitch", scene="b", osc=2) == "/param/b/osc/2/pitch"
    assert catalog.resolve_address("/param/a/filter/1/cutoff") == "/param/a/filter/1/cutoff"
    assert catalog.resolve_address("does_not_exist") is None


def test_search_filters() -> None:
    hits = catalog.search_catalog(query="cutoff")
    assert hits
    assert all("cutoff" in f"{h.key} {h.description} {' '.join(h.tags)}".lower() for h in hits)
    assert catalog.search_catalog(section="macro")
    assert len(catalog.search_catalog(section="macro")) == 8
    assert catalog.get_spec("filter1_type").choices[2] == "LP 24 dB"  # type: ignore[union-attr]


def test_listed_sections_are_the_sections_that_filter() -> None:
    from surge_xt_mcp import server

    listed = server.list_parameters()["sections"]
    assert listed == sorted(listed) and {"filter", "macro", "oscillator"} <= set(listed)
    for section in listed:
        assert catalog.search_catalog(section=section)
    assert not catalog.search_catalog(section="no-such-section")


def test_effect_names_accept_osc_labels_and_menu_names() -> None:
    assert catalog.effect_id("Rotary") == catalog.effect_id("rotary speaker") == 4
    assert catalog.effect_id(" Reverb 2 ") == 11
    assert catalog.effect_id("Shimmer") is None


def test_algorithm_scope_covers_oscillators_and_effects_only() -> None:
    assert catalog.algorithm_scope("/param/b/osc/3/type") == "/param/b/osc/3/param"
    assert catalog.algorithm_scope("/param/fx/send/2/type") == "/param/fx/send/2/param"
    assert catalog.algorithm_scope("/param/a/filter/1/type") is None
    assert catalog.algorithm_scope("/param/a/osc/1/pitch") is None


def test_verified_addresses_exist() -> None:
    """Every curated address must follow the live-verified scheme."""
    known_prefixes = (
        "/param/a/osc/",
        "/param/a/mixer/",
        "/param/a/filter/",
        "/param/a/aeg/",
        "/param/a/feg/",
        "/param/a/vlfo/",
        "/param/a/amp/",
        "/param/a/",
        "/param/global/",
        "/param/macro/",
    )
    for spec in catalog.CATALOG:
        concrete = spec.render()
        assert any(concrete.startswith(p) for p in known_prefixes), concrete
        assert "osc_" not in concrete and "amp_eg" not in concrete, concrete


INT_STEPS = ("/type", "/octave", "/param7", "/play_mode")


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("deep sub bass", "Bass"),
        ("warm evolving pad", "Pad"),
        ("snappy pluck arp", "Pluck"),
        ("screaming solo lead", "Lead"),
        ("lush strings", "Strings"),
        ("brass stab", "Brass"),
        ("glassy bell", "Bell"),
        ("drawbar organ", "Organ"),
        ("electric piano keys", "Keys"),
        ("slow drone", "Drone"),
        ("an unusual noise", "Custom"),
    ],
)
def test_design_families(text: str, title: str) -> None:
    recipe = recipes.design_sound(text)
    assert recipe.title == title
    assert recipe.start_patch == "Init Saw"
    addresses = [s.address for s in recipe.steps]
    assert len(set(addresses)) == len(addresses)
    assert all(a.startswith("/param/") for a in addresses)
    for step in recipe.steps:
        if step.address.endswith(INT_STEPS):
            assert float(step.value).is_integer(), step
        elif not (title == "Bell" and "/osc/1/param" in step.address):  # FM ratios are raw
            assert 0.0 <= step.value <= 1.0, step
    # A selector always precedes the numbered controls it defines.
    for index, address in enumerate(addresses):
        scope = catalog.algorithm_scope(address)
        if scope:
            assert not any(a.startswith(scope) for a in addresses[:index])


@pytest.mark.parametrize(
    ("text", "family"),
    [
        ("deep evolving drone", "Drone"),  # "deep" contains "ep"
        ("subtle airy texture", "Drone"),  # "subtle" contains "sub"
        ("sharp lead", "Lead"),  # "sharp" contains "arp"
        ("unstable keys", "Keys"),  # "unstable" contains "stab"
        ("monkey pad", "Pad"),  # "monkey" contains "key"
    ],
)
def test_keywords_match_whole_words(text: str, family: str) -> None:
    assert recipes.design_sound(text).title == family


def _value(recipe: recipes.SoundRecipe, suffix: str) -> float:
    return next(s.value for s in recipe.steps if s.address.endswith(suffix))


def test_recipe_values_are_real_units() -> None:
    assert recipes.cutoff_from_hz(440.0) == pytest.approx(60 / 130)
    assert recipes.envelope_from_seconds(1.0) == pytest.approx(8 / 13)
    assert recipes.glide_from_seconds(0.125) == pytest.approx(0.5)
    assert recipes.lfo_rate_from_hz(1.0) == pytest.approx(7 / 16)
    assert recipes.level_from_db(-18.0) == pytest.approx(0.5, abs=0.002)
    assert recipes.cutoff_from_hz(1e9) == 1.0 and recipes.envelope_from_seconds(1e-9) == 0.0
    pad = recipes.design_sound("pad")
    assert _value(pad, "filter/1/cutoff") == pytest.approx(recipes.cutoff_from_hz(900.0))
    assert _value(pad, "aeg/attack") == pytest.approx(recipes.envelope_from_seconds(0.7))
    assert "900 Hz" in next(s.reason for s in pad.steps if s.address.endswith("filter/1/cutoff"))


def test_recipe_makes_its_moves_audible() -> None:
    """Detune needs unison voices, cutoff needs a filter and a layer needs to be unmuted."""
    pad = recipes.design_sound("wide pad")
    assert _value(pad, "osc/1/param7") >= 2 and _value(pad, "osc/1/param6") > 0
    assert _value(pad, "filter/1/type") == recipes.FILTER_LP24
    assert _value(pad, "mixer/osc2/mute") == 0 and _value(pad, "mixer/osc3/mute") == 1
    assert _value(pad, "amp/width") == 1.0
    single = recipes.design_sound("pluck")
    assert _value(single, "osc/1/param7") == 1
    assert not any(s.address.endswith("osc/1/param6") for s in single.steps)
    assert _value(single, "mixer/osc2/mute") == 1


def test_design_modifiers_move_the_sound() -> None:
    dark, plain, bright = (
        _value(recipes.design_sound(f"{word} pad"), "filter/1/cutoff")
        for word in ("dark", "plain", "bright")
    )
    assert dark < plain < bright
    assert _value(recipes.design_sound("pad"), "aeg/release") < _value(
        recipes.design_sound("long pad"), "aeg/release"
    )
    glide = recipes.design_sound("lead with glide")
    assert _value(glide, "play_mode") == recipes.PLAY_MONO_FINGERED
    assert _value(glide, "portamento") == pytest.approx(recipes.glide_from_seconds(0.12))
    scene_b = recipes.design_sound("evolving pad with reverb and delay", scene="b")
    assert {s.address.split("/")[2] for s in scene_b.steps} == {"b", "fx", "global"}
    # Scene B has to be the active scene, or a Single-mode patch keeps playing scene A.
    assert (scene_b.steps[0].address, scene_b.steps[0].value) == ("/param/global/active_scene", 1)
    assert _value(recipes.design_sound("pad"), "global/active_scene") == 0
    assert [s.address for s in scene_b.steps if "/fx/" in s.address] == [
        "/param/fx/b/3/type",
        "/param/fx/b/3/deactivate",
        "/param/fx/b/3/param11",
        "/param/fx/b/4/type",
        "/param/fx/b/4/deactivate",
        "/param/fx/b/4/param10",
    ]
    # A route needs a known LFO shape at full amplitude, whatever the patch had before.
    assert _value(scene_b, "vlfo/1/type") == 0 and _value(scene_b, "vlfo/1/amplitude") == 1
    assert not any("vlfo" in s.address for s in recipes.design_sound("dry pluck").steps)
    assert [(m.source, m.target) for m in scene_b.modulations] == [
        ("vlfo_1", "/param/b/filter/1/cutoff")
    ]
    assert not recipes.design_sound("dry pluck").modulations


def test_voicing_words_and_glide_agree() -> None:
    """A chord request must not keep a mono family's glide, and a glide request keeps its mode."""
    chords = recipes.design_sound("chord lead")
    assert _value(chords, "play_mode") == recipes.PLAY_POLY and _value(chords, "portamento") == 0
    assert _value(recipes.design_sound("lead"), "portamento") > 0
    sliding = recipes.design_sound("polyphonic lead with glide")
    assert _value(sliding, "play_mode") == recipes.PLAY_POLY
    assert _value(sliding, "portamento") == pytest.approx(recipes.glide_from_seconds(0.12))
    assert "from the last" in next(
        s.reason for s in sliding.steps if s.address.endswith("portamento")
    )
    assert (
        _value(recipes.design_sound("mono glide bass"), "play_mode") == recipes.PLAY_MONO_FINGERED
    )
    assert _value(recipes.design_sound("mono pad"), "play_mode") == recipes.PLAY_MONO


def test_width_and_sub_requests_reach_every_family() -> None:
    # FM2 has no unison voices, so a wide bell gets its width from a chorus instead.
    bell = recipes.design_sound("wide bell")
    assert _value(bell, "fx/a/2/type") == recipes.FX_CHORUS
    assert not any(s.address.startswith("/param/fx/") for s in recipes.design_sound("bell").steps)
    # "sub" names the bass family only when no other family is mentioned.
    pad = recipes.design_sound("pad with sub")
    assert pad.title == "Pad" and _value(pad, "osc/1/param4") == pytest.approx(0.4)
    assert not any(s.address.endswith("osc/1/param4") for s in recipes.design_sound("pad").steps)
    assert recipes.design_sound("808 sub").title == "Bass"
    assert recipes.design_sound("warm basses").title == "Bass"


def test_times_below_the_shortest_stage_say_so() -> None:
    floor = recipes.ENVELOPE_FLOOR_SECONDS
    assert recipes.envelope_from_seconds(0.001) == recipes.envelope_from_seconds(floor) == 0.0
    assert recipes.envelope_from_seconds(0.0) == 0.0  # no logarithm of zero
    assert recipes.envelope_from_seconds(floor * 2) == pytest.approx(1 / 13)
    attack = next(
        s for s in recipes.design_sound("pluck").steps if s.address.endswith("aeg/attack")
    )
    assert attack.value == 0.0 and "as fast as Surge XT allows" in attack.reason
    assert "0.001" not in attack.reason


def test_note_names() -> None:
    assert recipes.note_name_to_midi("C4") == 60
    assert recipes.note_name_to_midi("A4") == 69
    assert recipes.note_name_to_midi("F#3") == 54
    assert recipes.note_name_to_midi("Bb2") == 46
    assert recipes.note_name_to_midi("60") == 60
    with pytest.raises(ValueError):
        recipes.note_name_to_midi("H2")
    with pytest.raises(ValueError):
        recipes.note_name_to_midi("999")


@pytest.mark.parametrize("name", ["/mod/mw", "/param/", "/param/a filter", "/param/*"])
def test_raw_address_requires_concrete_parameter(name: str) -> None:
    assert catalog.resolve_address(name) is None
    assert catalog.resolve_address("osc_pitch", scene="c") is None
    assert catalog.resolve_address("osc_pitch", osc=4) is None
