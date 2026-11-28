"""Curated Surge XT parameter catalog.

Surge XT exposes several hundred parameters over OSC. The authoritative,
always-correct catalog is the live one: when Surge XT is running, the server
fetches it with ``/q/all_params``. This curated layer gives agents stable,
human-meaningful names for the controls that matter in sound design and maps
them to Surge XT OSC addresses. Every value on the wire is a normalized
float in the range 0.0-1.0; use ``get_parameter`` to read the display string
Surge XT itself reports (for example ``"1200 Hz"``) alongside the float.

Address templates use ``{scene}`` (``a`` or ``b``) and ``{osc}`` (``1``-``3``).
If a curated address is rejected by your Surge XT build, call
``list_parameters`` while connected to discover the exact live addresses and
use ``set_parameter`` with the raw address.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParamSpec:
    key: str
    address: str
    section: str
    description: str
    tags: tuple[str, ...] = ()

    def render(self, scene: str = "a", osc: int = 1) -> str:
        return self.address.replace("{scene}", scene).replace("{osc}", str(osc))


def _p(key: str, address: str, section: str, description: str, tags: str = "") -> ParamSpec:
    return ParamSpec(
        key=key,
        address=address,
        section=section,
        description=description,
        tags=tuple(tags.split()) if tags else (),
    )


CATALOG: tuple[ParamSpec, ...] = (
    # Oscillators (per scene, per oscillator).
    _p(
        "osc_type",
        "/param/osc_{scene}_{osc}/type",
        "oscillator",
        "Oscillator algorithm (Classic, Modern, Wavetable, Window, Sine, FM2, "
        "FM3, String, Twist, Alias, S&H Noise, Audio Input).",
        "osc wave algorithm",
    ),
    _p(
        "osc_pitch",
        "/param/osc_{scene}_{osc}/pitch",
        "oscillator",
        "Oscillator pitch in semitones relative to the played note.",
        "osc pitch tune",
    ),
    _p(
        "osc_octave",
        "/param/osc_{scene}_{osc}/octave",
        "oscillator",
        "Oscillator octave offset.",
        "osc pitch tune",
    ),
    _p(
        "osc_level",
        "/param/osc_{scene}_{osc}/level",
        "oscillator",
        "Oscillator level into the mixer/filter block.",
        "osc level mix volume",
    ),
    _p(
        "osc_pan",
        "/param/osc_{scene}_{osc}/pan",
        "oscillator",
        "Oscillator stereo pan.",
        "osc pan stereo",
    ),
    _p(
        "osc_width",
        "/param/osc_{scene}_{osc}/width",
        "oscillator",
        "Unison stereo width for this oscillator.",
        "osc width stereo unison",
    ),
    _p(
        "osc_detune",
        "/param/osc_{scene}_{osc}/detune",
        "oscillator",
        "Unison detune amount. Higher values sound wider and more chorused.",
        "osc detune unison chorus wide",
    ),
    _p(
        "osc_count",
        "/param/osc_{scene}_{osc}/count",
        "oscillator",
        "Unison voice count (1-16).",
        "osc unison voices",
    ),
    _p(
        "osc_mute",
        "/param/osc_{scene}_{osc}/mute",
        "oscillator",
        "Mute this oscillator (0 = on, 1 = muted).",
        "osc mute",
    ),
    _p(
        "osc_solo",
        "/param/osc_{scene}_{osc}/solo",
        "oscillator",
        "Solo this oscillator.",
        "osc solo",
    ),
    _p(
        "osc_keytrack",
        "/param/osc_{scene}_{osc}/keytrack",
        "oscillator",
        "Keyboard tracking for oscillator pitch.",
        "osc keytrack",
    ),
    _p(
        "osc_retrigger",
        "/param/osc_{scene}_{osc}/retrigger",
        "oscillator",
        "Retrigger oscillator phase on each note.",
        "osc retrigger phase",
    ),
    # Filter.
    _p(
        "filter1_type",
        "/param/filter_1/type",
        "filter",
        "Filter 1 algorithm (lowpass/highpass/bandpass/notch/comb and ladder variants).",
        "filter type",
    ),
    _p(
        "filter1_cutoff",
        "/param/filter_1/cutoff",
        "filter",
        "Filter 1 cutoff frequency. The single most expressive sound-design control.",
        "filter cutoff bright dark",
    ),
    _p(
        "filter1_resonance",
        "/param/filter_1/resonance",
        "filter",
        "Filter 1 resonance. High values whistle and self-oscillate on some models.",
        "filter resonance",
    ),
    _p("filter2_type", "/param/filter_2/type", "filter", "Filter 2 algorithm.", "filter type"),
    _p(
        "filter2_cutoff",
        "/param/filter_2/cutoff",
        "filter",
        "Filter 2 cutoff frequency.",
        "filter cutoff",
    ),
    _p(
        "filter2_resonance",
        "/param/filter_2/resonance",
        "filter",
        "Filter 2 resonance.",
        "filter resonance",
    ),
    _p(
        "filter_balance",
        "/param/filter_balance",
        "filter",
        "Balance between filter 1 and filter 2 in dual configurations.",
        "filter balance",
    ),
    _p(
        "filter_config",
        "/param/filter_configuration",
        "filter",
        "Filter routing configuration (single, serial, parallel, dual variants).",
        "filter routing",
    ),
    _p(
        "filter_feedback",
        "/param/filter_feedback",
        "filter",
        "Filter feedback amount where the routing supports it.",
        "filter feedback drive",
    ),
    _p(
        "filter_keytrack",
        "/param/filter_1/keytrack",
        "filter",
        "Filter 1 cutoff keyboard tracking.",
        "filter keytrack",
    ),
    # Envelopes (amp + filter EG per scene).
    _p(
        "amp_attack",
        "/param/amp_eg/a",
        "envelope",
        "Amplitude envelope attack time.",
        "env attack amp",
    ),
    _p(
        "amp_decay",
        "/param/amp_eg/d",
        "envelope",
        "Amplitude envelope decay time.",
        "env decay amp",
    ),
    _p(
        "amp_sustain",
        "/param/amp_eg/s",
        "envelope",
        "Amplitude envelope sustain level.",
        "env sustain amp",
    ),
    _p(
        "amp_release",
        "/param/amp_eg/r",
        "envelope",
        "Amplitude envelope release time. Long values make pads and tails.",
        "env release amp pad tail",
    ),
    _p(
        "filter_attack",
        "/param/filter_eg/a",
        "envelope",
        "Filter envelope attack time.",
        "env attack filter",
    ),
    _p(
        "filter_decay",
        "/param/filter_eg/d",
        "envelope",
        "Filter envelope decay time.",
        "env decay filter",
    ),
    _p(
        "filter_sustain",
        "/param/filter_eg/s",
        "envelope",
        "Filter envelope sustain level.",
        "env sustain filter",
    ),
    _p(
        "filter_release",
        "/param/filter_eg/r",
        "envelope",
        "Filter envelope release time.",
        "env release filter",
    ),
    _p(
        "filter_env_amount",
        "/param/filter_eg/amount",
        "envelope",
        "How much the filter envelope moves the cutoff (envelope depth).",
        "env filter amount depth punch",
    ),
    # LFOs.
    _p(
        "lfo1_rate",
        "/param/lfo_1/rate",
        "lfo",
        "LFO 1 rate. Can be tempo-synced via the tempo_sync extended option.",
        "lfo rate speed wobble",
    ),
    _p(
        "lfo1_shape",
        "/param/lfo_1/shape",
        "lfo",
        "LFO 1 waveform shape (sine, triangle, square, saw, noise variants).",
        "lfo shape",
    ),
    _p(
        "lfo1_amount",
        "/param/lfo_1/magnitude",
        "lfo",
        "LFO 1 output amount (combine with modulation routing for depth).",
        "lfo amount depth",
    ),
    # Global / mixer / voicing.
    _p("scene_volume", "/param/volume", "global", "Scene output volume.", "volume level"),
    _p("scene_pan", "/param/pan", "global", "Scene stereo pan.", "pan stereo"),
    _p(
        "pitch_bend_depth",
        "/param/pitch_bend_depth",
        "global",
        "Pitch bend range in semitones.",
        "pitch bend",
    ),
    _p(
        "portamento",
        "/param/portamento",
        "global",
        "Portamento (glide) time between notes.",
        "glide portamento",
    ),
    _p(
        "play_mode",
        "/param/play_mode",
        "global",
        "Voice mode: poly, mono, mono (single trigger), latch variants.",
        "mono poly mode",
    ),
    _p(
        "scene_mode",
        "/param/scene_mode",
        "global",
        "Scene mode: single, split, dual (layer), channel split variants.",
        "scene split layer",
    ),
    _p(
        "active_scene",
        "/param/active_scene",
        "global",
        "Which scene (A/B) is active in single mode.",
        "scene",
    ),
    # Macros (performance controls 1-8).
    _p("macro_1", "/param/macro/1", "macro", "Performance macro 1.", "macro"),
    _p("macro_2", "/param/macro/2", "macro", "Performance macro 2.", "macro"),
    _p("macro_3", "/param/macro/3", "macro", "Performance macro 3.", "macro"),
    _p("macro_4", "/param/macro/4", "macro", "Performance macro 4.", "macro"),
    _p("macro_5", "/param/macro/5", "macro", "Performance macro 5.", "macro"),
    _p("macro_6", "/param/macro/6", "macro", "Performance macro 6.", "macro"),
    _p("macro_7", "/param/macro/7", "macro", "Performance macro 7.", "macro"),
    _p("macro_8", "/param/macro/8", "macro", "Performance macro 8.", "macro"),
)

_BY_KEY: dict[str, ParamSpec] = {spec.key: spec for spec in CATALOG}

SECTIONS: tuple[str, ...] = tuple(sorted({spec.section for spec in CATALOG}))


def get_spec(key: str) -> ParamSpec | None:
    return _BY_KEY.get(key.strip().lower())


def search_catalog(query: str = "", section: str = "") -> list[ParamSpec]:
    needle = query.strip().lower()
    wanted_section = section.strip().lower()
    results: list[ParamSpec] = []
    for spec in CATALOG:
        if wanted_section and spec.section != wanted_section:
            continue
        if needle:
            haystack = f"{spec.key} {spec.description} {' '.join(spec.tags)}".lower()
            if needle not in haystack:
                continue
        results.append(spec)
    return results


def resolve_address(name: str, scene: str = "a", osc: int = 1) -> str | None:
    """Map a friendly key (or raw OSC address) to a concrete OSC address."""
    raw = name.strip()
    if raw.startswith("/param/") or raw.startswith("/mod/"):
        return raw
    spec = get_spec(raw)
    if spec is None:
        return None
    return spec.render(scene=scene.lower(), osc=osc)
