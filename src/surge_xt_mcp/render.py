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
import json
import math
import os
import subprocess
import sys
import tempfile
import wave
from functools import lru_cache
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
            "Install numpy in the Python environment running the MCP server.",
        }
    return dict(_probe_bindings())


@lru_cache(maxsize=1)
def _probe_bindings() -> dict[str, object]:
    # Keep native loader diagnostics and library crashes away from protocol stdout.
    try:
        probe = subprocess.run(
            [sys.executable, "-c", "import numpy,surgepy; from surgepy import createSurge"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "reason": f"Native import failed: {exc}. {RENDER_HELP}"}
    if probe.returncode:
        return {
            "available": False,
            "reason": f"Native import failed (exit {probe.returncode}). {RENDER_HELP}",
        }
    return {"available": True, "reason": "Verified surgepy and numpy imports."}


RENDER_TIMEOUT_SECONDS = 120


def render_notes(
    notes: list[int],
    seconds: float = 2.0,
    velocity: int = 100,
    patch_path: str = "",
    output_path: str = "",
) -> dict[str, object]:
    """Render in a child process. Native console output must never reach MCP stdio."""
    status = render_status()
    if not status["available"]:
        return {"ok": False, "rendered": False, **status}
    try:
        if not 1 <= len(notes) <= 32 or any(not 0 <= n <= 127 for n in notes):
            raise ValueError("Supply 1-32 MIDI notes in the range 0-127.")
        if not 0.1 <= seconds <= 30 or not 1 <= velocity <= 127:
            raise ValueError("Use 0.1-30 seconds and velocity 1-127.")
        patch = Path(patch_path).expanduser().resolve() if patch_path else None
        if patch and (patch.suffix.lower() != ".fxp" or not patch.is_file()):
            raise ValueError("Select an existing .fxp patch file.")
        out = Path(output_path).expanduser().resolve()
        if out.suffix.lower() != ".wav":
            raise ValueError("Supply an output file with the .wav extension.")
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out.parent) as folder:
            wav = Path(folder) / "preview.wav"
            receipt = Path(folder) / "result.json"
            request = {
                "notes": notes,
                "seconds": seconds,
                "velocity": velocity,
                "patch_path": str(patch) if patch else "",
                "output_path": str(wav),
            }
            child = subprocess.run(
                [sys.executable, "-m", "surge_xt_mcp.render", str(receipt)],
                input=json.dumps(request).encode(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=RENDER_TIMEOUT_SECONDS,
                check=False,
            )
            if child.returncode or not receipt.is_file():
                raise ValueError(
                    f"surgepy worker exited with code {child.returncode}. "
                    "Check the native bindings and the Surge XT data installation."
                )
            result: dict[str, object] = json.loads(receipt.read_text(encoding="utf-8"))
            if result["rendered"]:
                os.replace(wav, out)
                result["file"] = str(out)
            return result
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "rendered": False, "reason": str(exc)}


def _render(
    notes: list[int], seconds: float, velocity: int, patch_path: str, output_path: str
) -> dict[str, object]:
    np: Any = importlib.import_module("numpy")
    synth = importlib.import_module("surgepy").createSurge(float(SAMPLE_RATE))
    if patch_path and not synth.loadPatch(patch_path):
        raise ValueError(f"surgepy could not load patch: {patch_path}")
    synth.process()
    block_samples = int(np.asarray(synth.getOutput()).shape[-1])
    samples = round(seconds * SAMPLE_RATE)
    n_blocks = math.ceil(samples / block_samples)
    buffer = synth.createMultiBlock(n_blocks)
    for note in notes:
        synth.playNote(0, note, velocity)
    release_block = max(1, int(n_blocks * 0.7))
    synth.processMultiBlock(buffer, 0, release_block)
    for note in notes:
        synth.releaseNote(0, note, 0)
    if n_blocks > release_block:
        synth.processMultiBlock(buffer, release_block, n_blocks - release_block)
    audio = np.asarray(buffer, dtype=np.float32)
    if audio.shape != (2, n_blocks * block_samples) or not np.isfinite(audio).all():
        raise ValueError(f"Invalid surgepy stereo output with shape {audio.shape}.")
    audio = audio[:, :samples].T
    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(audio**2)))
    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(output_path, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())
    return {
        "ok": True,
        "rendered": True,
        "sample_rate": SAMPLE_RATE,
        "seconds": samples / SAMPLE_RATE,
        "notes": notes,
        "peak": round(peak, 4),
        "rms": round(rms, 4),
        "silent": peak < 0.001,
    }


if __name__ == "__main__":
    try:
        outcome = _render(**json.load(sys.stdin))
    except (ValueError, OSError, RuntimeError, ImportError, AttributeError) as exc:
        outcome = {
            "ok": False,
            "rendered": False,
            "reason": f"Check surgepy, the patch and the data installation: {exc}",
        }
    Path(sys.argv[1]).write_text(json.dumps(outcome), encoding="utf-8")
