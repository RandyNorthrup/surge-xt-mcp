"""Curated Surge XT parameter catalog.

Every address below was verified against a live Surge XT ``/q/all_params``
dump (774 parameters), cross-checked with the Surge XT source. Address
templates use ``{scene}`` (``a`` or ``b``), ``{osc}`` (``1``-``3``),
``{unit}`` (filter unit ``1``-``2``) and ``{lfo}`` (``1``-``6``).

Wire value semantics (from ``SurgeSynthProcessor::processBlockOSC`` and
``OpenSoundControl::sendParameter``):

- ``float`` params travel normalized 0.0-1.0 in both directions.
- ``int`` params travel as RAW values (for example oscillator type 0-11).
- ``bool`` params travel as 0.0/1.0.

``get_parameter`` always returns Surge XT's own display string alongside the
wire value, so agents can reason in real units (Hz, semitones, dB).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from surge_xt_mcp.osc_client import QueryResult, legacy_parameter

OSC_TYPES: tuple[str, ...] = (
    "Classic",
    "Sine",
    "Wavetable",
    "S&H Noise",
    "Audio Input",
    "FM3",
    "FM2",
    "Window",
    "Modern",
    "String",
    "Twist",
    "Alias",
)

# Labels Surge XT 1.3.4 reports over OSC, indexed by the wire ID.
EFFECT_TYPES = (
    "Off",
    "Delay",
    "Reverb 1",
    "Phaser",
    "Rotary",
    "Distortion",
    "EQ",
    "Freq Shift",
    "Conditioner",
    "Chorus",
    "Vocoder",
    "Reverb 2",
    "Flanger",
    "Ring Mod",
    "Airwindows",
    "Neuron",
    "Graphic EQ",
    "Resonator",
    "CHOW",
    "Exciter",
    "Ensemble",
    "Combulator",
    "Nimbus",
    "Tape",
    "Treemonster",
    "Waveshaper",
    "Mid-Side Tool",
    "Spring Reverb",
    "Bonsai",
    "Audio In",
)

# The effect menu spells four of them out in full.
_EFFECT_ALIASES = {
    "rotary speaker": 4,
    "frequency shifter": 7,
    "ring modulator": 13,
    "audio input": 29,
}


def effect_id(name: str) -> int | None:
    """Resolve an effect by its OSC label or its longer menu name."""
    wanted = name.strip().casefold()
    for index, label in enumerate(EFFECT_TYPES):
        if label.casefold() == wanted:
            return index
    return _EFFECT_ALIASES.get(wanted)


FILTER_TYPES: tuple[str, ...] = (
    "Off",
    "LP 12 dB",
    "LP 24 dB",
    "LP Legacy Ladder",
    "HP 12 dB",
    "HP 24 dB",
    "BP 12 dB",
    "N 12 dB",
    "FX Comb +",
    "FX Sample & Hold",
    "LP Vintage Ladder",
    "LP OB-Xd 12 dB",
    "LP OB-Xd 24 dB",
    "LP K35",
    "HP K35",
    "LP Diode Ladder",
    "LP Cutoff Warp",
    "HP Cutoff Warp",
    "N Cutoff Warp",
    "BP Cutoff Warp",
    "HP OB-Xd 12 dB",
    "N OB-Xd 12 dB",
    "BP OB-Xd 12 dB",
    "BP 24 dB",
    "N 24 dB",
    "FX Comb -",
    "FX Allpass",
    "FX Cutoff Warp AP",
    "LP Res Warp",
    "HP Res Warp",
    "N Res Warp",
    "BP Res Warp",
    "FX Res Warp AP",
    "MULTI Tri-pole",
)

FILTER_CONFIGS: tuple[str, ...] = (
    "Serial 1",
    "Serial 2",
    "Serial 3",
    "Dual 1",
    "Dual 2",
    "Stereo",
    "Ring",
    "Wide",
)

LFO_SHAPES: tuple[str, ...] = (
    "Sine",
    "Triangle",
    "Square",
    "Sawtooth",
    "Noise",
    "Sample & Hold",
    "Envelope",
    "Step Sequencer",
    "MSEG",
    "Formula",
)

FM_ROUTINGS: tuple[str, ...] = ("Off", "2 > 1", "3 > 2 > 1", "2 > 1 < 3")
CHARACTERS: tuple[str, ...] = ("Warm", "Neutral", "Bright")

PLAY_MODES: tuple[str, ...] = (
    "Poly",
    "Mono",
    "Mono (single trigger)",
    "Mono (fingered portamento)",
    "Mono (single trigger & fingered portamento)",
    "Latch (monophonic)",
)

SCENE_MODES: tuple[str, ...] = ("Single", "Key split", "Dual", "Channel split")


@dataclass(frozen=True)
class ParamSpec:
    key: str
    address: str
    section: str
    description: str
    kind: str = "float"  # "float" (0-1), "int" (raw), or "bool" (0/1)
    minimum: float = 0.0
    maximum: float = 1.0
    choices: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    def render(self, scene: str = "a", osc: int = 1, unit: int = 1, lfo: int = 1) -> str:
        return (
            self.address.replace("{scene}", scene)
            .replace("{osc}", str(osc))
            .replace("{unit}", str(unit))
            .replace("{lfo}", str(lfo))
        )


def _p(
    key: str,
    address: str,
    section: str,
    description: str,
    tags: str = "",
    kind: str = "float",
    minimum: float = 0.0,
    maximum: float = 1.0,
    choices: tuple[str, ...] = (),
) -> ParamSpec:
    return ParamSpec(
        key=key,
        address=address,
        section=section,
        description=description,
        kind=kind,
        minimum=minimum,
        maximum=maximum,
        choices=choices,
        tags=tuple(tags.split()) if tags else (),
    )


CATALOG: tuple[ParamSpec, ...] = (
    # Oscillators (per scene, per oscillator 1-3).
    _p(
        "osc_type",
        "/param/{scene}/osc/{osc}/type",
        "oscillator",
        "Oscillator algorithm as raw index 0-11 (0 Classic, 1 Sine, "
        "2 Wavetable, 3 S&H Noise, 4 Audio Input, 5 FM3, 6 FM2, 7 Window, "
        "8 Modern, 9 String, 10 Twist, 11 Alias).",
        "osc wave algorithm",
        kind="int",
        maximum=11,
        choices=OSC_TYPES,
    ),
    _p(
        "osc_pitch",
        "/param/{scene}/osc/{osc}/pitch",
        "oscillator",
        "Oscillator pitch in semitones relative to the played note.",
        "osc pitch tune",
    ),
    _p(
        "osc_octave",
        "/param/{scene}/osc/{osc}/octave",
        "oscillator",
        "Oscillator octave offset, raw -3 to 3.",
        "osc pitch tune",
        kind="int",
        minimum=-3,
        maximum=3,
    ),
    _p(
        "osc_detune",
        "/param/{scene}/osc/{osc}/param6",
        "oscillator",
        "Unison detune, 0-100 cents, on Classic, Sine, Wavetable, S&H Noise, Window, Modern "
        "and Alias oscillators. Raise osc_voices above 1 to hear it. Other algorithms reuse "
        "this slot, so read get_parameter first.",
        "osc detune unison chorus wide",
    ),
    _p(
        "osc_voices",
        "/param/{scene}/osc/{osc}/param7",
        "oscillator",
        "Unison voice count, raw 1-16, on the oscillators listed under osc_detune.",
        "osc unison voices",
        kind="int",
        minimum=1,
        maximum=16,
    ),
    _p(
        "osc_keytrack",
        "/param/{scene}/osc/{osc}/keytrack",
        "oscillator",
        "Keyboard tracking for oscillator pitch (0 off, 1 on).",
        "osc keytrack",
        kind="bool",
    ),
    _p(
        "osc_retrigger",
        "/param/{scene}/osc/{osc}/retrigger",
        "oscillator",
        "Retrigger oscillator phase on each note (0 off, 1 on).",
        "osc retrigger phase",
        kind="bool",
    ),
    _p(
        "osc_drift",
        "/param/{scene}/osc/drift",
        "oscillator",
        "Analog-style pitch drift shared by all oscillators in the scene.",
        "osc drift analog detune",
    ),
    _p(
        "fm_routing",
        "/param/{scene}/osc/fm_routing",
        "oscillator",
        "Oscillator FM routing as raw index 0-3 (0 Off, 1 2 > 1, 2 3 > 2 > 1, 3 2 > 1 < 3).",
        "osc fm routing",
        kind="int",
        maximum=3,
        choices=FM_ROUTINGS,
    ),
    _p(
        "fm_depth",
        "/param/{scene}/osc/fm_depth",
        "oscillator",
        "Oscillator FM depth, -48 to +24 dB. Needs fm_routing above 0.",
        "osc fm depth",
    ),
    # Mixer (per scene, per oscillator).
    _p(
        "osc_volume",
        "/param/{scene}/mixer/osc{osc}/volume",
        "mixer",
        "Oscillator level into the filter block.",
        "osc level mix volume",
    ),
    _p(
        "osc_mute",
        "/param/{scene}/mixer/osc{osc}/mute",
        "mixer",
        "Mute this oscillator (0 on, 1 muted).",
        "osc mute",
        kind="bool",
    ),
    _p(
        "osc_solo",
        "/param/{scene}/mixer/osc{osc}/solo",
        "mixer",
        "Solo this oscillator (0 off, 1 on).",
        "osc solo",
        kind="bool",
    ),
    _p(
        "noise_volume",
        "/param/{scene}/mixer/noise/volume",
        "mixer",
        "Noise generator level. Unmute it with noise_mute.",
        "noise level breath air",
    ),
    _p(
        "noise_mute",
        "/param/{scene}/mixer/noise/mute",
        "mixer",
        "Mute the noise generator (0 on, 1 muted). Init patches start muted.",
        "noise mute",
        kind="bool",
    ),
    _p(
        "noise_color",
        "/param/{scene}/mixer/noise/color",
        "mixer",
        "Noise color from dark to bright.",
        "noise color tone",
    ),
    # Filter (per scene; filter units 1-2).
    _p(
        "filter1_type",
        "/param/{scene}/filter/1/type",
        "filter",
        "Filter 1 algorithm as raw index 0-33 (0 Off, 1 LP 12 dB, 2 LP 24 dB, 4 HP 12 dB, "
        "6 BP 12 dB). Cutoff and resonance do nothing while it is Off.",
        "filter type lowpass highpass bandpass",
        kind="int",
        maximum=33,
        choices=FILTER_TYPES,
    ),
    _p(
        "filter1_cutoff",
        "/param/{scene}/filter/1/cutoff",
        "filter",
        "Filter 1 cutoff frequency. The single most expressive sound-design control.",
        "filter cutoff bright dark",
    ),
    _p(
        "filter1_resonance",
        "/param/{scene}/filter/1/resonance",
        "filter",
        "Filter 1 resonance. High values whistle and self-oscillate on some models.",
        "filter resonance",
    ),
    _p(
        "filter1_keytrack",
        "/param/{scene}/filter/1/keytrack",
        "filter",
        "Filter 1 cutoff keyboard tracking.",
        "filter keytrack",
    ),
    _p(
        "filter1_feg_amount",
        "/param/{scene}/filter/1/feg_amount",
        "filter",
        "How much the filter envelope moves filter 1 cutoff (envelope depth).",
        "env filter amount depth punch",
    ),
    _p(
        "filter2_type",
        "/param/{scene}/filter/2/type",
        "filter",
        "Filter 2 algorithm as raw index 0-33 (0 is Off).",
        "filter type lowpass highpass bandpass",
        kind="int",
        maximum=33,
        choices=FILTER_TYPES,
    ),
    _p(
        "filter2_cutoff",
        "/param/{scene}/filter/2/cutoff",
        "filter",
        "Filter 2 cutoff frequency.",
        "filter cutoff",
    ),
    _p(
        "filter2_resonance",
        "/param/{scene}/filter/2/resonance",
        "filter",
        "Filter 2 resonance.",
        "filter resonance",
    ),
    _p(
        "filter_balance",
        "/param/{scene}/filter/balance",
        "filter",
        "Balance between filter 1 and filter 2 in dual configurations.",
        "filter balance",
    ),
    _p(
        "filter_config",
        "/param/{scene}/filter/config",
        "filter",
        "Filter routing configuration as raw index 0-7.",
        "filter routing",
        kind="int",
        maximum=7,
        choices=FILTER_CONFIGS,
    ),
    _p(
        "filter_feedback",
        "/param/{scene}/filter/feedback",
        "filter",
        "Filter feedback amount where the routing supports it.",
        "filter feedback drive",
    ),
    _p(
        "filter1_subtype",
        "/param/{scene}/filter/1/subtype",
        "filter",
        "Filter 1 variant, raw 0-15. Its meaning depends on the type; read the display string.",
        "filter subtype drive slope",
        kind="int",
        maximum=15,
    ),
    _p(
        "filter2_feg_amount",
        "/param/{scene}/filter/2/feg_amount",
        "filter",
        "How much the filter envelope moves filter 2 cutoff.",
        "env filter amount depth",
    ),
    _p(
        "highpass",
        "/param/{scene}/highpass",
        "filter",
        "Scene high-pass before the filters. Raise it to clear low-end rumble.",
        "highpass lowcut rumble thin",
    ),
    _p(
        "waveshaper_type",
        "/param/{scene}/waveshaper/type",
        "filter",
        "Waveshaper model between the filters, raw 0-42 (0 is Off).",
        "waveshaper distortion saturation",
        kind="int",
        maximum=42,
    ),
    _p(
        "waveshaper_drive",
        "/param/{scene}/waveshaper/drive",
        "filter",
        "Waveshaper drive, -24 to +24 dB.",
        "waveshaper drive distortion saturation",
    ),
    # Envelopes (amplitude + filter EG, per scene).
    _p(
        "amp_attack",
        "/param/{scene}/aeg/attack",
        "envelope",
        "Amplitude envelope attack time.",
        "env attack amp",
    ),
    _p(
        "amp_decay",
        "/param/{scene}/aeg/decay",
        "envelope",
        "Amplitude envelope decay time.",
        "env decay amp",
    ),
    _p(
        "amp_sustain",
        "/param/{scene}/aeg/sustain",
        "envelope",
        "Amplitude envelope sustain level.",
        "env sustain amp",
    ),
    _p(
        "amp_release",
        "/param/{scene}/aeg/release",
        "envelope",
        "Amplitude envelope release time. Long values make pads and tails.",
        "env release amp pad tail",
    ),
    _p(
        "feg_attack",
        "/param/{scene}/feg/attack",
        "envelope",
        "Filter envelope attack time.",
        "env attack filter",
    ),
    _p(
        "feg_decay",
        "/param/{scene}/feg/decay",
        "envelope",
        "Filter envelope decay time.",
        "env decay filter",
    ),
    _p(
        "feg_sustain",
        "/param/{scene}/feg/sustain",
        "envelope",
        "Filter envelope sustain level.",
        "env sustain filter",
    ),
    _p(
        "feg_release",
        "/param/{scene}/feg/release",
        "envelope",
        "Filter envelope release time.",
        "env release filter",
    ),
    # Voice LFO 1 (per scene; LFOs 1-6 share the layout).
    _p(
        "lfo1_rate",
        "/param/{scene}/vlfo/1/rate",
        "lfo",
        "Voice LFO 1 rate. Can be tempo-synced via the tempo_sync extended option.",
        "lfo rate speed wobble",
    ),
    _p(
        "lfo1_shape",
        "/param/{scene}/vlfo/1/type",
        "lfo",
        "Voice LFO 1 waveform as raw index 0-9.",
        "lfo shape",
        kind="int",
        maximum=9,
        choices=LFO_SHAPES,
    ),
    _p(
        "lfo1_amplitude",
        "/param/{scene}/vlfo/1/amplitude",
        "lfo",
        "Voice LFO 1 output amplitude (combine with modulation routing for depth).",
        "lfo amount depth",
    ),
    # Amplifier / scene output (per scene).
    _p(
        "amp_volume",
        "/param/{scene}/amp/volume",
        "amp",
        "Scene output volume.",
        "volume level",
    ),
    _p("amp_pan", "/param/{scene}/amp/pan", "amp", "Scene stereo pan.", "pan stereo"),
    _p(
        "amp_width",
        "/param/{scene}/amp/width",
        "amp",
        "Scene stereo width.",
        "width stereo wide",
    ),
    # Voicing (per scene).
    _p(
        "pitchbend_up",
        "/param/{scene}/pitchbend_up",
        "scene",
        "Pitch bend up range in semitones, raw 0-24.",
        "pitch bend",
        kind="int",
        maximum=24,
    ),
    _p(
        "pitchbend_down",
        "/param/{scene}/pitchbend_down",
        "scene",
        "Pitch bend down range in semitones, raw 0-24.",
        "pitch bend",
        kind="int",
        maximum=24,
    ),
    _p(
        "scene_pitch",
        "/param/{scene}/pitch",
        "scene",
        "Scene pitch offset, -7 to +7 semitones.",
        "pitch tune transpose",
    ),
    _p(
        "scene_octave",
        "/param/{scene}/octave",
        "scene",
        "Scene octave offset, raw -3 to 3.",
        "pitch octave transpose",
        kind="int",
        minimum=-3,
        maximum=3,
    ),
    _p(
        "portamento",
        "/param/{scene}/portamento",
        "scene",
        "Portamento (glide) time between notes.",
        "glide portamento",
    ),
    _p(
        "play_mode",
        "/param/{scene}/play_mode",
        "scene",
        "Voice mode as raw index 0-5 (0 Poly, 1 Mono, 2 Mono single trigger, "
        "3 Mono fingered portamento, 4 Mono single trigger and fingered portamento, 5 Latch).",
        "mono poly mode",
        kind="int",
        maximum=5,
        choices=PLAY_MODES,
    ),
    # Global.
    _p(
        "scene_mode",
        "/param/global/scene_mode",
        "global",
        "Scene mode as raw index 0-3 (0 Single, 1 Key split, 2 Dual layer, 3 Channel split).",
        "scene split layer",
        kind="int",
        maximum=3,
        choices=SCENE_MODES,
    ),
    _p(
        "active_scene",
        "/param/global/active_scene",
        "global",
        "Which scene (0 A, 1 B) is active in single mode.",
        "scene",
        kind="int",
        maximum=1,
    ),
    _p(
        "global_volume",
        "/param/global/volume",
        "global",
        "Master output volume.",
        "volume master level",
    ),
    _p(
        "polyphony_limit",
        "/param/global/polyphony_limit",
        "global",
        "Maximum simultaneous voices, raw 2-64.",
        "polyphony voices limit",
        kind="int",
        minimum=2,
        maximum=64,
    ),
    _p(
        "character",
        "/param/global/character",
        "global",
        "Classic-oscillator tone as raw index 0-2 (0 Warm, 1 Neutral, 2 Bright).",
        "character tone warm bright",
        kind="int",
        maximum=2,
        choices=CHARACTERS,
    ),
    _p(
        "split_point",
        "/param/global/split_point",
        "global",
        "Key split point as a MIDI note, raw 0-127. Used by the split scene modes.",
        "split key",
        kind="int",
        maximum=127,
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


def sections() -> tuple[str, ...]:
    """Every section of the curated catalog, sorted."""
    return tuple(sorted({spec.section for spec in CATALOG}))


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


PARAMETER_OPTIONS = frozenset(
    ("abs", "enable", "extend", "tempo_sync", "deform", "const_rate", "gliss", "retrig", "curve")
)


def option_parts(address: str) -> tuple[str, str] | None:
    base, _, last = address.rpartition("/")
    if last.endswith("+") and last[:-1] in PARAMETER_OPTIONS and base.startswith("/param/"):
        return base, last[:-1]
    return None


def resolve_address(
    name: str, scene: str = "a", osc: int = 1, unit: int = 1, lfo: int = 1
) -> str | None:
    """Map a friendly key (or raw OSC address) to a concrete OSC address."""
    raw = name.strip()
    if scene.lower() not in {"a", "b"} or osc not in range(1, 4):
        return None
    parts = option_parts(raw)
    if re.fullmatch(r"/param/(?:[a-zA-Z0-9_]+/)*[a-zA-Z0-9_]+", parts[0] if parts else raw):
        return raw
    spec = get_spec(raw)
    if spec is None:
        return None
    return spec.render(scene=scene.lower(), osc=osc, unit=unit, lfo=lfo)


_BY_ADDRESS = {
    spec.render(scene=scene, osc=osc): spec
    for spec in CATALOG
    for scene in ("a", "b")
    for osc in (1, 2, 3)
}


def spec_for_address(address: str) -> ParamSpec | None:
    """Look up a concrete address in either scene."""
    return _BY_ADDRESS.get(address)


def read_doc(args: tuple[object, ...]) -> dict[str, object] | None:
    if len(args) < 4 or args[1] not in ("float", "int", "bool"):
        return None
    try:
        minimum, maximum = float(str(args[2])), float(str(args[3]))
    except ValueError:
        return None
    if not (math.isfinite(minimum) and math.isfinite(maximum) and minimum <= maximum):
        return None
    return {"name": str(args[0]), "kind": str(args[1]), "min": minimum, "max": maximum}


def live_parameters(result: QueryResult) -> list[dict[str, object]]:
    """Join the synth's value, documentation and option packets by exact OSC address."""
    rows: dict[str, dict[str, object]] = {}
    for reply in result.replies:
        base = reply.address.removeprefix("/doc")
        if not base.startswith("/param/") or base.endswith(("+", "/ext")):
            continue
        row = rows.setdefault(base, {"address": base})
        if reply.address.startswith("/doc/"):
            row.update(read_doc(reply.args) or {})
        elif legacy := legacy_parameter(reply.args):
            row.update(value=legacy[0], display=legacy[1], kind=legacy[2])
        elif reply.args and isinstance(reply.args[0], (int, float)):
            row["value"] = reply.args[0]
            row["display"] = reply.args[1] if len(reply.args) > 1 else None
            if base.startswith("/param/macro/"):
                row.update(kind="float", min=0.0, max=1.0)
    return [rows[a] for a in sorted(rows) if "value" in rows[a]]


# Surge XT 1.3.4 Parameter::has_deformoptions and the parameter context menus.
# OSC advertises option names and current values, but omits mode labels and bounds.
_LFO_DEFORM_COUNTS = (3, 3, 0, 3, 0, 2, 3, 2, 0, 3)
_RING_MODES = (
    "Ring",
    "XOR 4 gradients 0",
    "XOR 4 gradients 1",
    "XOR 4 gradients 2",
    "XOR 4 gradients 3 legacy",
    "XOR 4 gradients 4 legacy",
    "XOR 4 gradients 3",
    "XOR 4 gradients 4",
    "XOR 9 gradients 0",
    "XOR 9 gradients 1",
    "XOR 9 gradients 2",
    "XOR 9 gradients 3",
    "XOR 9 gradients 4",
)
_FX_DEFORM = {
    (1, "param3"): (
        "Disabled",
        "Cubic soft clip",
        "Tanh soft clip",
        "Hard clip 0 dBFS",
        "Hard clip +18 dBFS",
    ),
    (23, "param1"): ("Normal", "Medium", "High", "Very high"),
    (28, "param2"): ("Stereo", "Mono"),
}


_SCENE_DEFORM = {
    "highpass": {i: f"{12 * (i + 1)} dB/oct" for i in range(4)},
    "mixer/rm1x2/volume": dict(enumerate(_RING_MODES)),
    "mixer/rm2x3/volume": dict(enumerate(_RING_MODES)),
    "mixer/noise/color": {0: "Stereo", 1: "Mono"},
    "aeg/release": {0: "Normal", 1: "Freeze release at sustain"},
}


def algorithm_scope(address: str) -> str | None:
    """Prefix of the numbered controls whose name, kind and range follow this type selector."""
    match = re.fullmatch(r"(/param/(?:[ab]/osc/[1-3]|fx/(?:[ab]|send|global)/[1-4]))/type", address)
    return match[1] + "/param" if match else None


def deform_type_address(address: str) -> str | None:
    if re.fullmatch(
        r"/param/(?:[ab]/(?:osc|[vs]lfo)/[1-6]|fx/(?:[ab]|send|global)/[1-4])/(?:param[0-9]+|deform)",
        address,
    ):
        return address.rsplit("/", 1)[0] + "/type"
    return None


def deform_modes(address: str, algorithm: int | None) -> dict[int, str] | None:
    """Return source-backed mode numbers. None denotes an OSC integer without a UI enumeration."""
    parts = address.split("/")
    selector = parts[-1]
    if parts[2] == "fx":
        names = _FX_DEFORM.get((algorithm, selector)) if algorithm is not None else None
        return dict(enumerate(names)) if names is not None else None
    control = "/".join(parts[3:])
    if control in _SCENE_DEFORM:
        return dict(_SCENE_DEFORM[control])
    if (
        parts[3] in ("vlfo", "slfo")
        and algorithm is not None
        and 0 <= algorithm < len(_LFO_DEFORM_COUNTS)
    ):
        count = _LFO_DEFORM_COUNTS[algorithm]
        return {i: f"Type {i + 1}" for i in range(count)} if count else {0: "Default"}
    if parts[3] == "osc":
        return _osc_deform_modes(algorithm, selector)
    return None


def _osc_deform_modes(algorithm: int | None, selector: str) -> dict[int, str] | None:
    if algorithm in (1, 5, 6):
        return {0: "Surge feedback", 1: "Vintage FM feedback"}
    if algorithm == 11:
        return {0: "Standard mask", 1: "Ramp unmasked above threshold"}
    if algorithm == 8:
        return {
            wave | sub | sync: f"{name}, {subname}, {syncname}"
            for wave, name in enumerate(("Triangle", "Square", "Sine"))
            for sub, subname in ((0, "normal octave"), (1024, "sub octave"))
            for sync, syncname in ((0, "follows sync"), (2048, "skips sync"))
        }
    if algorithm == 9 and selector == "param2":
        return {
            os | interp: f"{os_name}, {interp_name}"
            for os, os_name in ((0, "default oversampling"), (2, "1x"), (4, "2x"))
            for interp, interp_name in (
                (0, "default interpolation"),
                (8, "zero order hold"),
                (16, "linear"),
                (32, "sinc"),
            )
        }
    if algorithm == 9 and selector == "param7":
        return {0: "Default", 64: "Static", 128: "Keytrack", 256: "Compensate"}
    return None
