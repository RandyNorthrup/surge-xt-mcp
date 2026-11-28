"""Optional headless rendering via the Surge XT Python bindings (surgepy).

The standard Surge XT installer does not ship ``surgepy``; it is built from
the Surge XT source with ``-DSURGE_BUILD_PYTHON_BINDINGS=ON``. This module
therefore treats rendering as an optional capability: when the bindings are
absent every function reports exactly that, and the live OSC tools keep
working. API used (from ``src/surge-python`` stubs): ``createSurge``,
``loadPatch``, ``playNote``, ``releaseNote``, ``createMultiBlock``,
``processMultiBlock`` and ``getOutput``.
"""

from __future__ import annotations

import importlib
import importlib.util
import wave
from pathlib import Path
from typing import Any

SAMPLE_RATE = 44100
RENDER_HELP = (
    "Offline rendering needs the Surge XT Python bindings (surgepy), which "
    "are not part of the standard Surge XT installer. Build them from "
    "https://github.com/surge-synthesizer/surge with "
    "SURGE_BUILD_PYTHON_BINDINGS=ON, or use the live OSC tools instead: "
    "open Surge XT, enable OSC In/Out, then design and audition in real time."
)


def render_status() -> dict[str, object]:
    # Optional native bindings are probed, never imported unconditionally:
    # they are absent on a standard Surge XT install by design.
    if importlib.util.find_spec("surgepy") is None:
        return {"available": False, "reason": RENDER_HELP}
    if importlib.util.find_spec("numpy") is None:
        return {
            "available": False,
            "reason": "surgepy is installed but numpy is missing. "
            'Install with: pip install "surge-xt-mcp[render]"',
        }
    return {"available": True, "reason": "surgepy and numpy detected."}


def _load_surgepy() -> Any:
    return importlib.import_module("surgepy")


def render_notes(
    notes: list[int],
    seconds: float = 2.0,
    velocity: int = 100,
    patch_path: str = "",
    output_path: str = "",
) -> dict[str, object]:
    """Render MIDI notes to a stereo 16-bit WAV file. Requires surgepy."""
    status = render_status()
    if not status["available"]:
        return {"rendered": False, **status}
    if not notes:
        return {"rendered": False, "reason": "No notes supplied."}
    if not output_path.strip():
        return {"rendered": False, "reason": "An output .wav path is required."}

    np: Any = importlib.import_module("numpy")

    surgepy = _load_surgepy()
    synth = surgepy.createSurge(float(SAMPLE_RATE))
    if patch_path.strip():
        loaded = synth.loadPatch(patch_path.strip())
        if not loaded:
            return {"rendered": False, "reason": f"surgepy could not load patch: {patch_path}"}

    # Discover the engine block size from a single processed block.
    synth.process()
    probe = np.asarray(synth.getOutput(), dtype=np.float32)
    block_samples = int(probe.shape[-1]) if probe.ndim >= 1 and probe.shape[-1] > 0 else 32
    if block_samples <= 0:
        block_samples = 32
    total_samples = max(block_samples, int(seconds * SAMPLE_RATE))
    n_blocks = total_samples // block_samples
    buffer = synth.createMultiBlock(n_blocks)
    for note in notes:
        synth.playNote(0, int(note), int(velocity))
    release_block = max(0, int(n_blocks * 0.7))
    # Render in two passes so notes release before the tail ends.
    synth.processMultiBlock(buffer, 0, release_block)
    for note in notes:
        synth.releaseNote(0, int(note), 0)
    if n_blocks > release_block:
        synth.processMultiBlock(buffer, release_block, n_blocks - release_block)
    audio = np.asarray(buffer, dtype=np.float32)
    # Normalize common layouts to (samples, 2): (blocks, 2, block) or (2, n).
    if audio.ndim == 3:
        audio = audio.transpose(0, 2, 1).reshape(-1, audio.shape[1])
    elif audio.ndim == 2 and audio.shape[0] == 2:
        audio = audio.T
    if audio.ndim != 2 or audio.shape[1] < 1:
        return {
            "rendered": False,
            "reason": f"Unexpected surgepy audio layout {audio.shape}; cannot write WAV.",
        }
    if audio.shape[1] == 1:
        audio = np.repeat(audio, 2, axis=1)
    audio = audio[:, :2]
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    rms = float(np.sqrt(np.mean(audio**2))) if audio.size else 0.0
    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
    out = Path(output_path.strip())
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())
    return {
        "rendered": True,
        "file": str(out),
        "sample_rate": SAMPLE_RATE,
        "seconds": round(len(audio) / SAMPLE_RATE, 3),
        "notes": notes,
        "peak": round(peak, 4),
        "rms": round(rms, 4),
        "silent": peak < 0.001,
    }
