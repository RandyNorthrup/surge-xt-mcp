"""Deterministic sound-design recipes.

The server never guesses silently: a text description is translated by the
transparent rules below into normalized (0.0-1.0) Surge XT parameter moves.
An agent can inspect the recipe, adjust it, then apply it. For exact display
values (Hz, seconds, percent), read the patch back with ``get_parameter``
after applying — Surge XT reports its own display strings over OSC.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Normalized anchors. Surge XT maps these to real units per parameter;
# 0.5 is always the parameter's center/default region.
DARK_CUTOFF = 0.25
NEUTRAL_CUTOFF = 0.55
BRIGHT_CUTOFF = 0.8
LOW_RESONANCE = 0.15
PEAKY_RESONANCE = 0.65
FAST_ATTACK = 0.02
SOFT_ATTACK = 0.35
SHORT_RELEASE = 0.08
LONG_RELEASE = 0.7
NO_DETUNE = 0.0
LUSH_DETUNE = 0.45


@dataclass(frozen=True)
class RecipeStep:
    address: str
    value: float
    reason: str


@dataclass
class SoundRecipe:
    description: str
    title: str
    start_category: str
    steps: list[RecipeStep] = field(default_factory=list)
    audition: str = (
        "Play a low root note, then a chord. Compare dark/bright by moving filter cutoff."
    )
    notes: list[str] = field(default_factory=list)


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


def design_sound(description: str, scene: str = "a") -> SoundRecipe:
    """Translate a plain-English sound description into a parameter recipe."""
    text = description.strip().lower()
    scene = scene.lower() if scene.lower() in {"a", "b"} else "a"
    osc1 = f"/param/osc_{scene}_1"
    osc2 = f"/param/osc_{scene}_2"
    steps: list[RecipeStep] = []
    notes: list[str] = []

    def add(address: str, value: float, reason: str) -> None:
        steps.append(RecipeStep(address, _clamp(value), reason))

    if any(word in text for word in ("bass", "reese", "sub", "808")):
        title, category = "Bass", "Basses"
        add(f"{osc1}/type", 0.0, "Classic oscillator for a solid, predictable low end.")
        add(f"{osc1}/level", 0.85, "Lead with oscillator 1.")
        add(f"{osc2}/level", 0.35, "Oscillator 2 adds harmonics without swamping the sub.")
        add(
            f"{osc2}/detune",
            0.3 if "reese" in text else 0.08,
            "Reese basses breathe from detuned oscillators; plain subs stay tight.",
        )
        add("/param/filter_1/cutoff", 0.35, "Keep the low end focused; open for aggression.")
        add("/param/filter_1/resonance", 0.3, "A little resonance adds vocal character.")
        add("/param/play_mode", 0.25, "Mono-style playing keeps bass lines tight (verify live).")
        add("/param/portamento", 0.12, "Short glide connects bass notes smoothly.")
        add("/param/amp_eg/s", 0.8, "High sustain holds weight under the note.")
        add("/param/amp_eg/r", SHORT_RELEASE, "Short release stops mud between notes.")
    elif any(word in text for word in ("pad", "ambient", "atmospheric", "wash")):
        title, category = "Pad", "Pads"
        add(f"{osc1}/level", 0.7, "Balanced dual-oscillator bed.")
        add(f"{osc2}/level", 0.7, "Second oscillator for chorus movement.")
        add(f"{osc2}/detune", LUSH_DETUNE, "Detune is what makes a pad feel alive.")
        add(f"{osc1}/width", 0.7, "Wide stereo image.")
        add("/param/filter_1/cutoff", 0.5, "Mid cutoff keeps pads warm, not dull.")
        add("/param/amp_eg/a", SOFT_ATTACK, "Slow attack removes the keyboard thump.")
        add("/param/amp_eg/r", LONG_RELEASE, "Long release lets chords melt together.")
        add("/param/filter_eg/a", 0.3, "Filter swells with the amplitude.")
    elif any(word in text for word in ("pluck", "arp", "stab")):
        title, category = "Pluck", "Plucks"
        add(f"{osc1}/level", 0.8, "Single strong oscillator reads clearly in arpeggios.")
        add("/param/filter_1/cutoff", 0.65, "Open enough to hear the pick, closed enough to sit.")
        add("/param/filter_eg/amount", 0.6, "Envelope-driven cutoff is the pluck articulation.")
        add("/param/filter_eg/d", 0.25, "Fast filter decay makes the snap.")
        add("/param/amp_eg/d", 0.3, "Short amplitude decay.")
        add("/param/amp_eg/s", 0.05, "Near-zero sustain: the note is the decay.")
        add("/param/amp_eg/r", 0.15, "Brief tail, no wash.")
    elif any(word in text for word in ("lead", "solo", "melody")):
        title, category = "Lead", "Leads"
        add(f"{osc1}/level", 0.85, "Forward single-oscillator lead.")
        add(f"{osc2}/detune", 0.2, "Slight detune thickens without turning into a pad.")
        add("/param/filter_1/cutoff", BRIGHT_CUTOFF, "Leads need top-end presence.")
        add("/param/filter_1/resonance", 0.35, "Resonance adds sing and focus.")
        add("/param/portamento", 0.18, "Glide gives the lead its vocal slides.")
        add("/param/amp_eg/a", FAST_ATTACK, "Immediate attack for articulation.")
        add("/param/amp_eg/s", 0.85, "Sustains while the key is held.")
    elif any(word in text for word in ("key", "piano", "ep", "organ")):
        title, category = "Keys", "Keys"
        add("/param/filter_1/cutoff", 0.6, "Moderately open for key clarity.")
        add("/param/amp_eg/a", FAST_ATTACK, "Keys speak immediately.")
        add("/param/amp_eg/d", 0.45, "Natural key-like decay.")
        add("/param/amp_eg/s", 0.35, "Partial sustain like a struck instrument.")
        add("/param/amp_eg/r", 0.3, "Pedal-like release.")
    else:
        title, category = "Custom", "Templates"
        add(f"{osc1}/level", 0.75, "Start from a single clear oscillator.")
        add("/param/filter_1/cutoff", NEUTRAL_CUTOFF, "Neutral starting cutoff.")
        notes.append(
            "No family keyword matched; recipe is a neutral starting point. "
            "Mention bass, pad, pluck, lead, or keys for a specialized recipe."
        )

    # Shared modifiers, applied on top of the family recipe.
    if "dark" in text or "warm" in text or "mellow" in text:
        add("/param/filter_1/cutoff", DARK_CUTOFF, "Dark/warm request: close the filter.")
    if "bright" in text or "harsh" in text or "aggressive" in text:
        add("/param/filter_1/cutoff", BRIGHT_CUTOFF, "Bright/aggressive request: open the filter.")
        add("/param/filter_1/resonance", PEAKY_RESONANCE, "Resonance adds edge.")
    if "wide" in text or "stereo" in text:
        add(f"{osc1}/width", 0.85, "Wide request: maximize unison spread.")
        add(f"{osc2}/detune", max(LUSH_DETUNE, 0.5), "Detune widens the image further.")
    if "punchy" in text or "snappy" in text:
        add("/param/filter_eg/amount", 0.75, "Punch comes from filter envelope depth.")
        add("/param/filter_eg/d", 0.15, "Fast envelope decay makes the transient snap.")
        add("/param/amp_eg/a", FAST_ATTACK, "No fade-in on a punchy sound.")
    if "soft" in text or "gentle" in text:
        add("/param/amp_eg/a", SOFT_ATTACK, "Soft request: slow the attack.")
        add("/param/filter_1/resonance", LOW_RESONANCE, "Low resonance keeps it gentle.")
    if "long" in text or "evolving" in text or "cinematic" in text:
        add("/param/amp_eg/r", LONG_RELEASE, "Long release for evolving tails.")
        add(
            "/param/lfo_1/rate",
            0.2,
            "Slow LFO for gradual evolution (route it with set_modulation).",
        )
        notes.append("Route LFO 1 to filter cutoff with set_modulation for movement.")

    return SoundRecipe(
        description=description,
        title=title,
        start_category=category,
        steps=steps,
        notes=notes,
    )


_NOTE_OFFSETS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}


def note_name_to_midi(name: str) -> int:
    """Convert ``C4``, ``F#3``, ``Bb2`` or ``60`` to a MIDI note number."""
    raw = name.strip()
    if raw.lstrip("-").isdigit():
        value = int(raw)
        if 0 <= value <= 127:
            return value
        raise ValueError(f"MIDI note out of range 0-127: {name!r}")
    match = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d+)", raw)
    if match is None:
        raise ValueError(f"Cannot parse note name: {name!r} (try C4, F#3, Bb2, or 60)")
    letter, accidental, octave_text = match.groups()
    semitone = _NOTE_OFFSETS[letter.lower()]
    if accidental == "#":
        semitone += 1
    elif accidental == "b":
        semitone -= 1
    midi = (int(octave_text) + 1) * 12 + semitone
    if not 0 <= midi <= 127:
        raise ValueError(f"Note out of range 0-127: {name!r}")
    return midi
