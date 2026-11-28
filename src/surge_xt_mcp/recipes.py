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
    """Translate a plain-English sound description into a parameter recipe.

    All addresses use the verified ``/param/<scene>/<section>/...`` scheme.
    Float values are normalized 0.0-1.0; ``raw=True`` steps carry raw int
    values (oscillator type, play mode) that must not be clamped.
    """
    text = description.strip().lower()
    scene = scene.lower() if scene.lower() in {"a", "b"} else "a"
    p = f"/param/{scene}"
    osc1 = f"{p}/osc/1"
    osc2 = f"{p}/osc/2"
    cutoff = f"{p}/filter/1/cutoff"
    resonance = f"{p}/filter/1/resonance"
    aeg = f"{p}/aeg"
    feg = f"{p}/feg"
    steps: list[RecipeStep] = []
    notes: list[str] = []

    def add(address: str, value: float, reason: str, raw: bool = False) -> None:
        steps.append(RecipeStep(address, value if raw else _clamp(value), reason))

    if any(word in text for word in ("bass", "reese", "sub", "808")):
        title, category = "Bass", "Basses"
        add(f"{osc1}/type", 0, "Classic oscillator for a solid, predictable low end.", raw=True)
        add(f"{p}/mixer/osc1/volume", 0.85, "Lead with oscillator 1.")
        add(f"{p}/mixer/osc2/volume", 0.35, "Oscillator 2 adds harmonics without swamping the sub.")
        add(
            f"{osc2}/param6",
            0.3 if "reese" in text else 0.08,
            "Reese basses breathe from detuned oscillators; plain subs stay tight.",
        )
        add(cutoff, 0.35, "Keep the low end focused; open for aggression.")
        add(resonance, 0.3, "A little resonance adds vocal character.")
        add(f"{p}/play_mode", 1, "Mono playing keeps bass lines tight.", raw=True)
        add(f"{p}/portamento", 0.12, "Short glide connects bass notes smoothly.")
        add(f"{aeg}/sustain", 0.8, "High sustain holds weight under the note.")
        add(f"{aeg}/release", SHORT_RELEASE, "Short release stops mud between notes.")
    elif any(word in text for word in ("pad", "ambient", "atmospheric", "wash")):
        title, category = "Pad", "Pads"
        add(f"{p}/mixer/osc1/volume", 0.7, "Balanced dual-oscillator bed.")
        add(f"{p}/mixer/osc2/volume", 0.7, "Second oscillator for chorus movement.")
        add(f"{osc2}/param6", LUSH_DETUNE, "Detune is what makes a pad feel alive.")
        add(f"{p}/amp/width", 0.7, "Wide stereo image.")
        add(cutoff, 0.5, "Mid cutoff keeps pads warm, not dull.")
        add(f"{aeg}/attack", SOFT_ATTACK, "Slow attack removes the keyboard thump.")
        add(f"{aeg}/release", LONG_RELEASE, "Long release lets chords melt together.")
        add(f"{feg}/attack", 0.3, "Filter swells with the amplitude.")
    elif any(word in text for word in ("pluck", "arp", "stab")):
        title, category = "Pluck", "Plucks"
        add(f"{p}/mixer/osc1/volume", 0.8, "Single strong oscillator reads clearly in arpeggios.")
        add(cutoff, 0.65, "Open enough to hear the pick, closed enough to sit.")
        add(f"{p}/filter/1/feg_amount", 0.6, "Envelope-driven cutoff is the pluck articulation.")
        add(f"{feg}/decay", 0.25, "Fast filter decay makes the snap.")
        add(f"{aeg}/decay", 0.3, "Short amplitude decay.")
        add(f"{aeg}/sustain", 0.05, "Near-zero sustain: the note is the decay.")
        add(f"{aeg}/release", 0.15, "Brief tail, no wash.")
    elif any(word in text for word in ("lead", "solo", "melody")):
        title, category = "Lead", "Leads"
        add(f"{p}/mixer/osc1/volume", 0.85, "Forward single-oscillator lead.")
        add(f"{osc2}/param6", 0.2, "Slight detune thickens without turning into a pad.")
        add(cutoff, BRIGHT_CUTOFF, "Leads need top-end presence.")
        add(resonance, 0.35, "Resonance adds sing and focus.")
        add(f"{p}/portamento", 0.18, "Glide gives the lead its vocal slides.")
        add(f"{aeg}/attack", FAST_ATTACK, "Immediate attack for articulation.")
        add(f"{aeg}/sustain", 0.85, "Sustains while the key is held.")
    elif any(word in text for word in ("key", "piano", "ep", "organ")):
        title, category = "Keys", "Keys"
        add(cutoff, 0.6, "Moderately open for key clarity.")
        add(f"{aeg}/attack", FAST_ATTACK, "Keys speak immediately.")
        add(f"{aeg}/decay", 0.45, "Natural key-like decay.")
        add(f"{aeg}/sustain", 0.35, "Partial sustain like a struck instrument.")
        add(f"{aeg}/release", 0.3, "Pedal-like release.")
    else:
        title, category = "Custom", "Templates"
        add(f"{p}/mixer/osc1/volume", 0.75, "Start from a single clear oscillator.")
        add(cutoff, NEUTRAL_CUTOFF, "Neutral starting cutoff.")
        notes.append(
            "No family keyword matched; recipe is a neutral starting point. "
            "Mention bass, pad, pluck, lead, or keys for a specialized recipe."
        )

    # Shared modifiers, applied on top of the family recipe.
    if "dark" in text or "warm" in text or "mellow" in text:
        add(cutoff, DARK_CUTOFF, "Dark/warm request: close the filter.")
    if "bright" in text or "harsh" in text or "aggressive" in text:
        add(cutoff, BRIGHT_CUTOFF, "Bright/aggressive request: open the filter.")
        add(resonance, PEAKY_RESONANCE, "Resonance adds edge.")
    if "wide" in text or "stereo" in text:
        add(f"{p}/amp/width", 0.85, "Wide request: open the stereo image.")
        add(f"{osc2}/param6", max(LUSH_DETUNE, 0.5), "Detune widens the image further.")
    if "punchy" in text or "snappy" in text:
        add(f"{p}/filter/1/feg_amount", 0.75, "Punch comes from filter envelope depth.")
        add(f"{feg}/decay", 0.15, "Fast envelope decay makes the transient snap.")
        add(f"{aeg}/attack", FAST_ATTACK, "No fade-in on a punchy sound.")
    if "soft" in text or "gentle" in text:
        add(f"{aeg}/attack", SOFT_ATTACK, "Soft request: slow the attack.")
        add(resonance, LOW_RESONANCE, "Low resonance keeps it gentle.")
    if "long" in text or "evolving" in text or "cinematic" in text:
        add(f"{aeg}/release", LONG_RELEASE, "Long release for evolving tails.")
        add(
            f"{p}/vlfo/1/rate",
            0.2,
            "Slow LFO for gradual evolution (route it with set_modulation).",
        )
        notes.append(
            "Route voice LFO 1 (vlfo_1) to filter cutoff with set_modulation for movement."
        )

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
