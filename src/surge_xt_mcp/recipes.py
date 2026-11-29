"""Deterministic sound-design recipes written in real units.

The server never guesses silently. A description is matched against whole
words, a family supplies a complete starting voice, and modifiers adjust it.
Every value is chosen in real units (Hz, seconds, semitones, cents, dB) and
converted with the ranges Surge XT 1.3.4 reports in its ``/doc`` replies, so a
recipe step always carries the unit it aims for. An agent can inspect the
recipe, adjust it, then apply it. ``get_parameter`` reads back Surge XT's own
display string for each control.

Recipes assume a neutral voice. ``start_patch`` names the factory template that
provides one; applying a recipe to another patch keeps that patch's effects,
modulation routes and any control the recipe does not mention.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

# Ranges from Surge XT 1.3.4 /doc replies (Init Saw, scene A).
_CUTOFF_SEMITONES = (-60.0, 70.0)  # relative to 440 Hz
_ENVELOPE_LOG2_SECONDS = (-8.0, 5.0)
ENVELOPE_FLOOR_SECONDS = 2.0**-8  # about 3.9 ms
_GLIDE_LOG2_SECONDS = (-8.0, 2.0)
_LFO_LOG2_HZ = (-7.0, 9.0)
_FILTER_ENVELOPE_SEMITONES = (-96.0, 96.0)
_DISTORTION_DRIVE_DB = (-24.0, 24.0)
_DISTORTION_HIGH_CUT_HZ = 12000.0
_MAX_DETUNE_CENTS = 100.0
_MAX_UNISON_VOICES = 16
_REFERENCE_HZ = 440.0
_MIXER_DB_PER_DECADE = 60.0  # the mixer level is a cubic amplitude control
_MIN_CUTOFF_HZ = 40.0
_MAX_CUTOFF_HZ = 16000.0

# Wire IDs confirmed against Surge XT 1.3.4 display labels.
OSC_CLASSIC, OSC_SINE, OSC_FM2 = 0, 1, 6
FILTER_LP12, FILTER_LP24 = 1, 2
PLAY_POLY, PLAY_MONO, PLAY_MONO_FINGERED = 0, 1, 3
LFO_SINE = 0
FX_DELAY, FX_DISTORTION, FX_CHORUS, FX_REVERB2 = 1, 5, 9, 11
START_PATCH = "Init Saw"


def _normalize(value: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return min(1.0, max(0.0, (value - low) / (high - low)))


def cutoff_from_hz(hz: float) -> float:
    """Normalized filter cutoff for a frequency in Hz."""
    return _normalize(12.0 * math.log2(hz / _REFERENCE_HZ), _CUTOFF_SEMITONES)


def envelope_from_seconds(seconds: float) -> float:
    """Normalized envelope stage time for a duration in seconds. The shortest stage is 0."""
    if seconds <= ENVELOPE_FLOOR_SECONDS:
        return 0.0
    return _normalize(math.log2(seconds), _ENVELOPE_LOG2_SECONDS)


def _stage_text(stage: str, seconds: float) -> str:
    # Below the floor every request is the same wire value, so the step names that instead.
    if seconds <= ENVELOPE_FLOOR_SECONDS:
        return f"{stage.capitalize()} as fast as Surge XT allows."
    return f"{stage.capitalize()} {seconds:g} s."


def glide_from_seconds(seconds: float) -> float:
    """Normalized portamento time for a duration in seconds."""
    return _normalize(math.log2(seconds), _GLIDE_LOG2_SECONDS)


def lfo_rate_from_hz(hz: float) -> float:
    """Normalized LFO rate for a frequency in Hz."""
    return _normalize(math.log2(hz), _LFO_LOG2_HZ)


def filter_envelope_from_semitones(semitones: float) -> float:
    """Normalized filter-envelope depth for a sweep in semitones."""
    return _normalize(semitones, _FILTER_ENVELOPE_SEMITONES)


def bipolar(value: float) -> float:
    """Normalized value for a control that displays -100 % to +100 %."""
    return _normalize(value, (-1.0, 1.0))


def detune_from_cents(cents: float) -> float:
    """Normalized unison detune for a spread in cents."""
    return _normalize(cents, (0.0, _MAX_DETUNE_CENTS))


def level_from_db(decibels: float) -> float:
    """Normalized mixer level for a gain in dB (0 dB is full level)."""
    return min(1.0, max(0.0, math.pow(10.0, decibels / _MIXER_DB_PER_DECADE)))


@dataclass(frozen=True)
class RecipeStep:
    address: str
    value: float
    reason: str


@dataclass(frozen=True)
class RecipeModulation:
    source: str
    target: str
    depth: float
    reason: str


@dataclass
class SoundRecipe:
    description: str
    title: str
    start_category: str
    steps: list[RecipeStep] = field(default_factory=list)
    modulations: list[RecipeModulation] = field(default_factory=list)
    start_patch: str = START_PATCH
    audition: str = (
        "Play a low root note, then a chord. Compare dark/bright by moving filter cutoff."
    )
    notes: list[str] = field(default_factory=list)


@dataclass
class _Oscillator:
    algorithm: int
    label: str
    level_db: float = 0.0
    octave: int = 0
    voices: int = 1
    detune_cents: float = 10.0
    # (parameter number, wire value, reason) for controls specific to the algorithm.
    controls: list[tuple[int, float, str]] = field(default_factory=list)

    @property
    def has_unison(self) -> bool:
        return self.algorithm in (OSC_CLASSIC, OSC_SINE)


@dataclass
class _Envelope:
    attack: float
    decay: float
    sustain: float
    release: float


@dataclass
class _Voice:
    """One sound in real units. Modifiers edit it before it becomes OSC steps."""

    title: str
    category: str
    summary: str
    oscillators: list[_Oscillator]
    cutoff_hz: float
    amp: _Envelope
    filter_type: int = FILTER_LP24
    resonance: float = 0.1
    filter_sweep_semitones: float = 0.0
    filter_envelope: _Envelope = field(default_factory=lambda: _Envelope(0.001, 0.3, 0.3, 0.3))
    play_mode: int = PLAY_POLY
    glide_seconds: float = 0.0
    noise_db: float | None = None
    lfo_hz: float | None = None
    modulations: list[RecipeModulation] = field(default_factory=list)
    effects: dict[int, str] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    audition: str = (
        "Play a low root note, then a chord. Compare dark/bright by moving filter cutoff."
    )


def _saw(
    octave: int = 0, level_db: float = 0.0, voices: int = 1, detune_cents: float = 10.0
) -> _Oscillator:
    return _Oscillator(OSC_CLASSIC, "Classic sawtooth", level_db, octave, voices, detune_cents)


def _pulse(octave: int = 0, level_db: float = 0.0) -> _Oscillator:
    square = (1, bipolar(-1.0), "Shape -100 % turns the Classic oscillator into a pulse wave.")
    return _Oscillator(OSC_CLASSIC, "Classic pulse", level_db, octave, controls=[square])


def _sine(octave: int = 0, level_db: float = 0.0) -> _Oscillator:
    return _Oscillator(OSC_SINE, "Sine", level_db, octave)


def _bass(words: set[str]) -> _Voice:
    if words & {"sub", "808"}:
        voice = _Voice(
            title="Bass",
            category="Basses",
            summary="A pure sine sub that carries weight without harmonics.",
            oscillators=[_sine()],
            cutoff_hz=500.0,
            amp=_Envelope(0.003, 0.5, 1.0, 0.15),
            play_mode=PLAY_MONO,
        )
        if "808" in words:
            voice.amp = _Envelope(0.002, 1.2, 0.0, 0.4)
            voice.reasons["amp"] = "An 808 is a long decay to silence, not a held note."
        return voice
    reese = "reese" in words
    voice = _Voice(
        title="Bass",
        category="Basses",
        summary="A sawtooth with a pulse one octave down, played mono through a 24 dB low-pass.",
        oscillators=[
            _saw(voices=3 if reese else 1, detune_cents=30.0 if reese else 10.0),
            _pulse(octave=-1, level_db=-6.0),
        ],
        cutoff_hz=400.0 if reese else 220.0,
        resonance=0.2,
        filter_sweep_semitones=0.0 if reese else 30.0,
        filter_envelope=_Envelope(0.001, 0.22, 0.2, 0.15),
        amp=_Envelope(0.002, 0.4, 0.85, 0.12),
        play_mode=PLAY_MONO,
    )
    if reese:
        voice.reasons["unison"] = "A reese growls because detuned saws beat against each other."
    return voice


def _pluck(_: set[str]) -> _Voice:
    return _Voice(
        title="Pluck",
        category="Plucks",
        summary="A sawtooth whose filter snaps shut, so every note is its own decay.",
        oscillators=[_saw()],
        cutoff_hz=500.0,
        resonance=0.15,
        filter_sweep_semitones=42.0,
        filter_envelope=_Envelope(0.001, 0.18, 0.0, 0.18),
        amp=_Envelope(0.001, 0.45, 0.0, 0.3),
    )


def _bell(_: set[str]) -> _Voice:
    fm = _Oscillator(
        OSC_FM2,
        "FM2",
        controls=[
            (1, 0.45, "Modulator 1 at 45 % adds the metallic partials of a struck bell."),
            (2, 5.0, "Ratio 5 puts those partials well above the fundamental."),
            (3, 0.2, "A second, quieter modulator thickens the strike."),
            (4, 9.0, "Ratio 9 adds the glassy top."),
        ],
    )
    return _Voice(
        title="Bell",
        category="Keys",
        summary="Two-modulator FM with a long decay and no sustain.",
        oscillators=[fm],
        filter_type=FILTER_LP12,
        cutoff_hz=8000.0,
        resonance=0.0,
        amp=_Envelope(0.001, 1.8, 0.0, 1.5),
    )


def _pad(_: set[str]) -> _Voice:
    return _Voice(
        title="Pad",
        category="Pads",
        summary="Two unison sawtooth layers an octave apart with slow envelopes.",
        oscillators=[
            _saw(voices=5, detune_cents=16.0),
            _saw(octave=1, level_db=-9.0, voices=3, detune_cents=20.0),
        ],
        cutoff_hz=900.0,
        filter_sweep_semitones=12.0,
        filter_envelope=_Envelope(1.2, 2.0, 0.6, 2.0),
        amp=_Envelope(0.7, 1.5, 0.85, 1.8),
        reasons={"unison": "Unison voices are what make the detune audible and the pad wide."},
    )


def _strings(_: set[str]) -> _Voice:
    voice = _Voice(
        title="Strings",
        category="Pads",
        summary="A seven-voice sawtooth section with a bowed attack.",
        oscillators=[_saw(voices=7, detune_cents=22.0)],
        filter_type=FILTER_LP12,
        cutoff_hz=2500.0,
        amp=_Envelope(0.18, 1.0, 0.9, 0.5),
        lfo_hz=5.5,
    )
    voice.modulations.append(
        RecipeModulation("vlfo_1", "pitch", 0.01, "A 5.5 Hz vibrato of about 14 cents.")
    )
    return voice


def _brass(_: set[str]) -> _Voice:
    return _Voice(
        title="Brass",
        category="Brass",
        summary="A sawtooth whose filter opens just after the note starts, like a lip buzz.",
        oscillators=[_saw(voices=2, detune_cents=8.0)],
        cutoff_hz=350.0,
        filter_sweep_semitones=36.0,
        filter_envelope=_Envelope(0.06, 0.5, 0.55, 0.25),
        amp=_Envelope(0.03, 0.3, 0.9, 0.2),
    )


def _organ(_: set[str]) -> _Voice:
    return _Voice(
        title="Organ",
        category="Keys",
        summary="Three sine partials at 8', 4' and 2' like drawbars.",
        # Three stacked partials sum loudly, so the fundamental starts below full level.
        oscillators=[
            _sine(level_db=-6.0),
            _sine(octave=1, level_db=-12.0),
            _sine(octave=2, level_db=-18.0),
        ],
        filter_type=FILTER_LP12,
        cutoff_hz=8000.0,
        resonance=0.0,
        amp=_Envelope(0.003, 0.1, 1.0, 0.06),
    )


def _keys(_: set[str]) -> _Voice:
    tine = _sine()
    tine.controls.append((2, bipolar(0.24), "Feedback of 24 % adds an electric-piano bark."))
    return _Voice(
        title="Keys",
        category="Keys",
        summary="A sine with feedback that decays like a struck tine.",
        oscillators=[tine],
        filter_type=FILTER_LP12,
        cutoff_hz=3000.0,
        resonance=0.0,
        amp=_Envelope(0.002, 1.4, 0.25, 0.35),
    )


def _lead(_: set[str]) -> _Voice:
    return _Voice(
        title="Lead",
        category="Leads",
        summary="A three-voice sawtooth over a pulse, mono with a short glide.",
        oscillators=[_saw(voices=3, detune_cents=12.0), _pulse(level_db=-6.0)],
        cutoff_hz=2800.0,
        resonance=0.25,
        filter_sweep_semitones=12.0,
        filter_envelope=_Envelope(0.001, 0.3, 0.5, 0.2),
        amp=_Envelope(0.003, 0.3, 0.85, 0.18),
        play_mode=PLAY_MONO,
        glide_seconds=0.06,
    )


def _drone(_: set[str]) -> _Voice:
    voice = _Voice(
        title="Drone",
        category="Pads",
        summary="A wide sawtooth over a sine an octave down, with filtered noise and slow motion.",
        oscillators=[_saw(voices=7, detune_cents=30.0), _sine(octave=-1, level_db=-6.0)],
        cutoff_hz=600.0,
        amp=_Envelope(2.5, 2.0, 1.0, 5.0),
        noise_db=-24.0,
        lfo_hz=0.08,
    )
    voice.modulations.append(
        RecipeModulation(
            "vlfo_1", "filter/1/cutoff", 0.12, "A 12-second sweep keeps the drone moving."
        )
    )
    return voice


def _custom(_: set[str]) -> _Voice:
    voice = _Voice(
        title="Custom",
        category="Templates",
        summary="A single sawtooth through a half-open 24 dB low-pass.",
        oscillators=[_saw()],
        cutoff_hz=2000.0,
        amp=_Envelope(0.005, 0.4, 0.8, 0.25),
    )
    voice.notes.append(
        "No family keyword matched; recipe is a neutral starting point. Mention bass, pluck, "
        "bell, pad, strings, brass, organ, keys, lead or drone for a specialized recipe."
    )
    return voice


# First match wins, so a "pluck bass" is a bass and a "string pad" is a pad.
_FAMILIES = (
    ({"bass", "reese"}, _bass),
    ({"pluck", "plucked", "arp", "arpeggio", "harp"}, _pluck),
    ({"bell", "chime", "glockenspiel", "mallet", "kalimba"}, _bell),
    ({"pad", "ambient", "atmospheric", "atmosphere", "wash"}, _pad),
    ({"string", "ensemble", "orchestral", "violin", "cello"}, _strings),
    ({"brass", "horn", "trumpet", "trombone"}, _brass),
    ({"organ", "drawbar"}, _organ),
    ({"key", "keyboard", "piano", "ep", "rhodes", "wurlitzer"}, _keys),
    ({"lead", "solo", "melody"}, _lead),
    ({"drone", "texture", "soundscape"}, _drone),
)
# Words that name a family only when no other family is mentioned: a "sub pad" is a pad.
_WEAK_FAMILIES = (({"sub", "808"}, _bass),)


def _words(description: str) -> set[str]:
    """Whole words plus simple singular forms, so 'subtle' never reads as 'sub'."""
    found = set(re.findall(r"[a-z0-9]+", description.lower()))
    singular = {w[:-1] for w in found if len(w) > 3 and w.endswith("s")}
    singular |= {w[:-2] for w in found if len(w) > 4 and w.endswith("es")}  # basses, brasses
    return found | singular


def _unison(voice: _Voice, voices: int, cents: float, why: str) -> None:
    lead = voice.oscillators[0]
    if lead.has_unison:
        lead.voices = max(lead.voices, voices)
        lead.detune_cents = max(lead.detune_cents, cents)
        voice.reasons["unison"] = why
    else:
        # This algorithm has no unison voices to spread, so the width comes from a chorus.
        voice.effects.setdefault(2, "chorus")


def _modify(voice: _Voice, words: set[str]) -> None:
    if words & {"dark", "warm", "mellow", "muffled", "dull"}:
        voice.cutoff_hz *= 0.45
        voice.reasons["cutoff"] = "Dark request: the filter closes to less than half."
    if words & {"bright", "harsh", "aggressive", "sharp", "crisp", "screaming"}:
        voice.cutoff_hz *= 2.5
        voice.reasons["cutoff"] = "Bright request: the filter opens well over an octave."
        if words & {"harsh", "aggressive", "screaming"}:
            voice.resonance = min(0.7, voice.resonance + 0.2)
            voice.reasons["resonance"] = "Resonance adds an edge at the cutoff."
    if words & {"resonant", "squelchy", "acid"}:
        voice.resonance = 0.7
        voice.filter_sweep_semitones = max(voice.filter_sweep_semitones, 36.0)
        voice.reasons["resonance"] = "High resonance with a deep sweep makes the squelch."
    if words & {"wide", "stereo", "huge", "fat", "thick", "lush", "supersaw", "detuned"}:
        _unison(
            voice, 7, 24.0, "Wide request: seven detuned voices spread across the stereo field."
        )
    if words & {"punchy", "snappy", "tight"}:
        voice.filter_sweep_semitones = max(voice.filter_sweep_semitones + 12.0, 30.0)
        voice.filter_envelope.attack = 0.001
        voice.filter_envelope.decay = 0.12
        voice.amp.attack = 0.001
        voice.reasons["sweep"] = "Punch is a deep, fast filter sweep on an instant attack."
    if words & {"soft", "gentle", "smooth"}:
        voice.amp.attack = max(voice.amp.attack, 0.12)
        voice.resonance = min(voice.resonance, 0.1)
        voice.cutoff_hz *= 0.8
        voice.reasons["amp"] = "Soft request: a slower attack and no resonant edge."
    if words & {"swell", "slow"}:
        voice.amp.attack = max(voice.amp.attack, 1.0)
        voice.reasons["amp"] = "Slow request: the sound takes a second to arrive."
    if words & {"short", "staccato", "stab", "plucky", "plucked"}:
        voice.amp.sustain = min(voice.amp.sustain, 0.2)
        voice.amp.decay = min(voice.amp.decay, 0.25)
        voice.amp.release = min(voice.amp.release, 0.12)
        voice.reasons["amp"] = "Short request: a quick decay and almost no tail."
    if words & {"long", "evolving", "cinematic", "moving"}:
        voice.amp.release = max(voice.amp.release, 3.0)
        voice.reasons["amp"] = "Long request: the tail rings for three seconds."
        if words & {"evolving", "cinematic", "moving"} and not voice.modulations:
            voice.lfo_hz = 0.1
            voice.modulations.append(
                RecipeModulation(
                    "vlfo_1", "filter/1/cutoff", 0.1, "A ten-second filter sweep adds movement."
                )
            )
    if words & {"wobble", "wobbly", "dubstep", "wub"}:
        voice.lfo_hz = 3.0
        voice.modulations = [
            RecipeModulation("vlfo_1", "filter/1/cutoff", 0.3, "A 3 Hz filter wobble.")
        ]
    if "vibrato" in words and not voice.modulations:
        voice.lfo_hz = 5.5
        voice.modulations.append(
            RecipeModulation("vlfo_1", "pitch", 0.012, "A 5.5 Hz vibrato of about 17 cents.")
        )
    glide = bool(words & {"glide", "gliding", "portamento", "legato", "slide"})
    if glide:
        voice.glide_seconds = max(voice.glide_seconds, 0.12)
        voice.play_mode = PLAY_MONO_FINGERED
        voice.reasons["glide"] = "Glide request: overlapping notes slide over 120 ms."
    if words & {"mono", "monophonic"}:
        # Fingered mono keeps the requested glide for overlapping notes only.
        voice.play_mode = PLAY_MONO_FINGERED if glide else PLAY_MONO
    if words & {"poly", "polyphonic", "chord"}:
        voice.play_mode = PLAY_POLY
        if glide:
            voice.reasons["glide"] = "Glide request: each note slides from the last over 120 ms."
        else:
            # A family's own glide belongs to its mono voicing. Chords should not slide.
            voice.glide_seconds = 0.0
    if "sub" in words and voice.title != "Bass" and voice.oscillators[0].algorithm == OSC_CLASSIC:
        voice.oscillators[0].controls.append(
            (4, 0.4, "Sub-oscillator at 40 % adds weight one octave down.")
        )
    if words & {"noisy", "breathy", "airy", "noise"}:
        voice.noise_db = -18.0
    if words & {"distorted", "distortion", "gritty", "dirty", "overdriven", "crunchy"}:
        voice.effects[1] = "distortion"
    if words & {"chorus", "chorused"}:
        voice.effects[2] = "chorus"
    if words & {"delay", "echo", "echoes", "echoing"}:
        voice.effects[3] = "delay"
    if words & {"reverb", "hall", "space", "spacious", "cathedral", "cinematic", "ambient"}:
        voice.effects[4] = "reverb"
    voice.cutoff_hz = min(_MAX_CUTOFF_HZ, max(_MIN_CUTOFF_HZ, voice.cutoff_hz))


def _steps(voice: _Voice, scene: str) -> list[RecipeStep]:
    p = f"/param/{scene}"
    steps: list[RecipeStep] = []

    def add(address: str, value: float, reason: str) -> None:
        steps.append(RecipeStep(address, value, reason.strip()))

    add(
        "/param/global/active_scene",
        float(scene == "b"),
        f"Scene {scene.upper()} is the one this recipe shapes. In Single mode only the "
        "active scene sounds.",
    )
    for number in (1, 2, 3):
        mixer = f"{p}/mixer/osc{number}"
        if number > len(voice.oscillators):
            add(f"{mixer}/mute", 1.0, f"The recipe uses no oscillator {number}.")
            continue
        osc = voice.oscillators[number - 1]
        base = f"{p}/osc/{number}"
        why = voice.summary if number == 1 else f"Layer {number}: {osc.label}."
        # The algorithm goes first: it decides what the numbered controls below mean.
        add(f"{base}/type", float(osc.algorithm), f"{osc.label} oscillator. {why}")
        for control, value, reason in osc.controls:
            add(f"{base}/param{control}", value, reason)
        add(
            f"{base}/octave",
            float(osc.octave),
            f"Octave {osc.octave:+d}." if osc.octave else "Octave 0.",
        )
        if osc.has_unison:
            voices = min(_MAX_UNISON_VOICES, osc.voices)
            if voices == 1:
                add(f"{base}/param7", 1.0, "A single voice, so no unison detune.")
            else:
                unison = voice.reasons.get("unison", "Several voices make the detune audible.")
                add(f"{base}/param7", float(voices), f"{voices} unison voices. {unison}")
                cents = osc.detune_cents
                add(f"{base}/param6", detune_from_cents(cents), f"{cents:g} cents of detune.")
        add(f"{mixer}/mute", 0.0, f"Oscillator {number} is part of the sound.")
        add(f"{mixer}/volume", level_from_db(osc.level_db), f"Level {osc.level_db:g} dB.")

    noise = f"{p}/mixer/noise"
    if voice.noise_db is None:
        add(f"{noise}/mute", 1.0, "No noise layer.")
    else:
        add(f"{noise}/mute", 0.0, "Noise adds breath and air.")
        add(f"{noise}/volume", level_from_db(voice.noise_db), f"Noise at {voice.noise_db:g} dB.")

    filt = f"{p}/filter/1"
    slope = "24 dB" if voice.filter_type == FILTER_LP24 else "12 dB"
    add(
        f"{filt}/type",
        float(voice.filter_type),
        f"{slope} low-pass. Cutoff has no effect while off.",
    )
    add(
        f"{filt}/cutoff",
        cutoff_from_hz(voice.cutoff_hz),
        f"Cutoff {voice.cutoff_hz:.0f} Hz. "
        + voice.reasons.get("cutoff", "The family's natural brightness."),
    )
    add(
        f"{filt}/resonance",
        voice.resonance,
        f"Resonance {voice.resonance:.0%}. " + voice.reasons.get("resonance", ""),
    )
    add(
        f"{filt}/feg_amount",
        filter_envelope_from_semitones(voice.filter_sweep_semitones),
        f"Filter envelope sweeps {voice.filter_sweep_semitones:+g} semitones. "
        + voice.reasons.get("sweep", ""),
    )
    for name, envelope, why in (
        ("aeg", voice.amp, voice.reasons.get("amp", "The family's loudness shape.")),
        ("feg", voice.filter_envelope, "The shape of the filter sweep."),
    ):
        if name == "feg" and not voice.filter_sweep_semitones:
            continue
        for stage, seconds in (
            ("attack", envelope.attack),
            ("decay", envelope.decay),
            ("release", envelope.release),
        ):
            add(
                f"{p}/{name}/{stage}",
                envelope_from_seconds(seconds),
                f"{_stage_text(stage, seconds)} {why}",
            )
        add(f"{p}/{name}/sustain", envelope.sustain, f"Sustain {envelope.sustain:.0%}. {why}")

    mode = {PLAY_POLY: "Poly", PLAY_MONO: "Mono", PLAY_MONO_FINGERED: "Mono, fingered glide"}
    add(f"{p}/play_mode", float(voice.play_mode), f"{mode[voice.play_mode]} voicing.")
    if voice.glide_seconds:
        add(
            f"{p}/portamento",
            glide_from_seconds(voice.glide_seconds),
            voice.reasons.get("glide", f"A {voice.glide_seconds * 1000:g} ms glide joins notes."),
        )
    else:
        add(f"{p}/portamento", 0.0, "No glide.")
    add(f"{p}/amp/width", bipolar(1.0), "Full stereo width.")
    if voice.lfo_hz is not None:
        add(f"{p}/vlfo/1/type", float(LFO_SINE), "A sine LFO moves the target smoothly.")
        add(f"{p}/vlfo/1/amplitude", 1.0, "Full LFO amplitude, so the route depth sets the amount.")
        add(
            f"{p}/vlfo/1/rate",
            lfo_rate_from_hz(voice.lfo_hz),
            f"Voice LFO 1 at {voice.lfo_hz:g} Hz.",
        )

    # Insert effects sit in signal order. Each type goes before the control that depends on it.
    fx = f"/param/fx/{scene}"
    for slot, effect in sorted(voice.effects.items()):
        active = (f"{fx}/{slot}/deactivate", 0.0, f"Effect slot {slot} is switched on.")
        if effect == "distortion":
            add(f"{fx}/{slot}/type", float(FX_DISTORTION), "Distortion adds grit before the space.")
            add(*active)
            add(f"{fx}/{slot}/param5", _normalize(12.0, _DISTORTION_DRIVE_DB), "Drive +12 dB.")
            # Both of the effect's high cuts start at 440 Hz, which buries the grit.
            open_cut = cutoff_from_hz(_DISTORTION_HIGH_CUT_HZ)
            add(f"{fx}/{slot}/param4", open_cut, "Pre-drive high cut opened to 12 kHz.")
            add(f"{fx}/{slot}/param10", open_cut, "Post-drive high cut opened to 12 kHz.")
        elif effect == "chorus":
            add(f"{fx}/{slot}/type", float(FX_CHORUS), "Chorus thickens and widens.")
            add(*active)
            add(f"{fx}/{slot}/param7", 0.5, "Chorus mix 50 %.")
        elif effect == "delay":
            add(f"{fx}/{slot}/type", float(FX_DELAY), "Delay adds echoes.")
            add(*active)
            add(f"{fx}/{slot}/param11", 0.25, "Delay mix 25 % keeps the dry note in front.")
        else:
            add(f"{fx}/{slot}/type", float(FX_REVERB2), "Reverb 2 places the sound in a room.")
            add(*active)
            add(f"{fx}/{slot}/param10", 0.3, "Reverb mix 30 %.")
    return steps


def design_sound(description: str, scene: str = "a") -> SoundRecipe:
    """Translate a plain-English sound description into a parameter recipe.

    Float steps are normalized 0.0-1.0. Algorithm, voice-count, octave, play-mode
    and effect-type steps carry Surge XT's raw integers.
    """
    scene = scene.lower() if scene.lower() in {"a", "b"} else "a"
    words = _words(description)
    build = next(
        (make for keywords, make in (*_FAMILIES, *_WEAK_FAMILIES) if words & keywords), _custom
    )
    voice = build(words)
    _modify(voice, words)
    prefix = f"/param/{scene}/"
    modulations = [
        RecipeModulation(m.source, prefix + m.target, m.depth, m.reason) for m in voice.modulations
    ]
    notes = list(voice.notes)
    notes.append(
        f"Load the {START_PATCH} template first for a predictable result. Applied to another "
        "patch, the recipe keeps that patch's effects, routes and untouched controls."
    )
    if modulations:
        notes.append("Pass modulations to apply_recipe together with the steps to add the motion.")
    return SoundRecipe(
        description=description,
        title=voice.title,
        start_category=voice.category,
        steps=_steps(voice, scene),
        modulations=modulations,
        audition=voice.audition,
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
