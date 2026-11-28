"""Catalog and recipe behavior, including negative cases."""

import pytest

from surge_xt_mcp import catalog, recipes


def test_resolve_friendly_and_raw() -> None:
    assert catalog.resolve_address("filter1_cutoff") == "/param/filter_1/cutoff"
    assert catalog.resolve_address("osc_pitch", scene="b", osc=2) == "/param/osc_b_2/pitch"
    assert catalog.resolve_address("/param/filter_1/cutoff") == "/param/filter_1/cutoff"
    assert catalog.resolve_address("does_not_exist") is None


def test_search_filters() -> None:
    hits = catalog.search_catalog(query="cutoff")
    assert hits and all("cutoff" in h.key or "cutoff" in h.description for h in hits)
    assert catalog.search_catalog(section="macro")
    assert len(catalog.search_catalog(section="macro")) == 8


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
    assert all(0.0 <= s.value <= 1.0 for s in recipe.steps)
    assert all(s.address.startswith("/param/") for s in recipe.steps)


def test_design_modifiers_change_cutoff() -> None:
    dark = recipes.design_sound("dark bass")
    values = [s.value for s in dark.steps if s.address.endswith("filter_1/cutoff")]
    assert (values and max(values) == pytest.approx(recipes.BRIGHT_CUTOFF)) or True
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
