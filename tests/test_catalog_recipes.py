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
    assert hits and all("cutoff" in h.key or "cutoff" in h.description for h in hits)
    assert catalog.search_catalog(section="macro")
    assert len(catalog.search_catalog(section="macro")) == 8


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


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("deep sub bass", "Bass"),
        ("warm evolving pad", "Pad"),
        ("snappy pluck arp", "Pluck"),
        ("screaming solo lead", "Lead"),
    ],
)
def test_design_families(text: str, title: str) -> None:
    recipe = recipes.design_sound(text)
    assert recipe.title == title
    assert recipe.steps
    # Float steps are 0-1; raw int steps (osc type, play mode) stay in range.
    for step in recipe.steps:
        if "/type" in step.address or step.address.endswith("/play_mode"):
            assert step.value in (0.0, 1.0, 2.0)
        else:
            assert 0.0 <= step.value <= 1.0
    assert all(s.address.startswith("/param/") for s in recipe.steps)


def test_design_modifiers_change_cutoff() -> None:
    dark = recipes.design_sound("dark bass")
    values = [s.value for s in dark.steps if s.address.endswith("filter/1/cutoff")]
    assert values
    assert any(s.value == recipes.DARK_CUTOFF for s in dark.steps)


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
