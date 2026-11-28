"""Surge note identities and beat-based polyphonic performance scores."""

from __future__ import annotations

import math
import struct
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

from surge_xt_mcp.osc_client import wire_integer
from surge_xt_mcp.recipes import note_name_to_midi

Expression = Literal["volume", "pitch", "pan", "timbre", "pressure"]
EXPRESSION_RANGES = {
    "volume": (0.0, 4.0),
    "pitch": (-120.0, 120.0),
    "pan": (0.0, 1.0),
    "timbre": (0.0, 1.0),
    "pressure": (0.0, 1.0),
}
MIN_HZ = 8.176
MAX_HZ = 12543.854
MAX_SCORE_NOTES = 16384
MAX_SCORE_EVENTS = 131072
MAX_SCORE_SECONDS = 1800
MAX_HELD = 256
# Above all Surge-generated IDs (MIDI key or Hz * 10000). Float32 spacing is 16 here.
_FIRST_AUTO_ID = 1 << 27
_END_AUTO_ID = 1 << 28
_ID_STEP = 16


def check_id(note_id: int) -> None:
    if note_id < 1 or not wire_integer(note_id):
        raise ValueError("Use a positive int32 note ID exactly representable as an OSC float32.")


def check_expression(parameter: str, value: float) -> None:
    bounds = EXPRESSION_RANGES.get(parameter)
    if bounds is None:
        raise ValueError("Choose volume, pitch, pan, timbre or pressure.")
    if not bounds[0] <= value <= bounds[1]:
        raise ValueError(f"Use {bounds[0]:g} to {bounds[1]:g} for {parameter}.")


def pitch_spec(note: str | int | None, frequency_hz: float | None) -> tuple[str, float]:
    if (note is None) == (frequency_hz is None):
        raise ValueError("Supply exactly one of note or frequency_hz.")
    if frequency_hz is not None:
        if not MIN_HZ <= frequency_hz <= MAX_HZ:
            raise ValueError(f"Use a frequency from {MIN_HZ} to {MAX_HZ} Hz.")
        return "/fnote", frequency_hz
    return "/mnote", float(note_name_to_midi(str(note)))


@dataclass(frozen=True)
class Voice:
    id: int
    address: str
    pitch: float
    explicit: bool


class Voices:
    """Owned note-ons. The caller serializes access with the playback lock."""

    def __init__(self) -> None:
        self.held: dict[int, Voice] = {}
        self._next_id = _FIRST_AUTO_ID

    def start(
        self,
        send: Callable[..., None],
        address: str,
        pitch: float,
        velocity: int,
        note_id: int | None = None,
        *,
        implicit: bool = False,
    ) -> Voice:
        if not 1 <= velocity <= 127:
            raise ValueError("Use a note-on velocity from 1 to 127.")
        if note_id is not None:
            check_id(note_id)
            if note_id in self.held:
                raise ValueError(
                    f"Note ID {note_id} is already held. Release it or choose another."
                )
        if len(self.held) >= MAX_HELD:
            raise ValueError(f"Release a voice before starting more than {MAX_HELD} held notes.")
        default_id = int(pitch)
        if implicit and address == "/fnote":
            # Match both JUCE float32 decoding and the synth's float multiplication.
            wire_pitch = struct.unpack("f", struct.pack("f", pitch))[0]
            default_id = int(struct.unpack("f", struct.pack("f", wire_pitch * 10000))[0])
        explicit = not implicit or default_id in self.held
        if note_id is None:
            if explicit:
                while self._next_id in self.held:
                    self._advance()
                note_id = self._next_id
                self._advance()
            else:
                note_id = default_id
        voice = Voice(note_id, address, pitch, explicit)
        args = (float(note_id),) if explicit else ()
        send(address, pitch, float(velocity), *args)
        self.held[note_id] = voice
        return voice

    def _advance(self) -> None:
        self._next_id += _ID_STEP
        if self._next_id == _END_AUTO_ID:
            self._next_id = _FIRST_AUTO_ID

    def release(self, send: Callable[..., None], voice: Voice, velocity: int = 0) -> None:
        if not 0 <= velocity <= 127:
            raise ValueError("Use a release velocity from 0 to 127.")
        if self.held.get(voice.id) is voice:
            args = (float(voice.id),) if voice.explicit else ()
            send(voice.address + "/rel", voice.pitch, float(velocity), *args)
            del self.held[voice.id]

    def release_owned(self, send: Callable[..., None], voices: list[Voice]) -> None:
        # One failed datagram must not prevent releases for the other voices.
        error = None
        for voice in voices:
            try:
                self.release(send, voice)
            except OSError as exc:
                error = exc
        if error is not None:
            raise error


class ExpressionPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    at: float = Field(ge=0, description="Beats after this note starts")
    parameter: Expression
    value: float


class ScoreNote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    at: float = Field(default=0.0, ge=0, description="Start beat, counting from zero")
    duration: float = Field(gt=0, description="Duration in beats")
    note: str | int | None = None
    frequency_hz: float | None = None
    velocity: int = Field(default=100, ge=1, le=127)
    release_velocity: int = Field(default=0, ge=0, le=127)
    expression: list[ExpressionPoint] = Field(default_factory=list, max_length=1024)


def _score_schema() -> dict[str, object]:
    item = ScoreNote.model_json_schema()
    definitions = item.pop("$defs")
    item["properties"]["expression"]["items"] = definitions["ExpressionPoint"]
    return {"type": "array", "minItems": 1, "maxItems": MAX_SCORE_NOTES, "items": item}


# Publish the complete schema while retaining structured tool errors for invalid scores.
ScoreInput = Annotated[list[dict[str, object]], WithJsonSchema(_score_schema())]


@dataclass(frozen=True)
class ScoreEvent:
    seconds: float
    voice: int
    action: Literal["on", "off", "expression"]
    address: str
    value: float
    velocity: int = 0


@dataclass
class PlaybackRun:
    """Bounded status of the most recent score, guarded by the server playback lock."""

    notes: int
    total_events: int
    duration: float
    stop: threading.Event
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    started: float = field(default_factory=time.monotonic)
    done: threading.Event = field(default_factory=threading.Event)
    finished: float | None = None
    processed: int = 0
    state: str = "playing"
    error: str | None = None

    def status(self) -> dict[str, object]:
        return {
            "performance_id": self.id,
            "state": self.state,
            "notes": self.notes,
            "event_count": self.total_events,
            "events_processed": self.processed,
            "duration_seconds": self.duration,
            "elapsed_seconds": (self.finished or time.monotonic()) - self.started,
            "stopped": self.stop.is_set(),
            "error": self.error,
        }


def compile_score(notes: list[dict[str, object]], bpm: float) -> list[ScoreEvent]:
    if not math.isfinite(bpm) or bpm <= 0:
        raise ValueError("Tempo must be a finite positive BPM.")
    if not 1 <= len(notes) <= MAX_SCORE_NOTES:
        raise ValueError(f"Supply 1Ã¢â‚¬â€œ{MAX_SCORE_NOTES} score notes.")
    beat = 60 / bpm
    events: list[ScoreEvent] = []
    for index, item in enumerate(notes):
        try:
            entry = ScoreNote.model_validate(item)
            address, pitch = pitch_spec(entry.note, entry.frequency_hz)
            start = entry.at * beat
            end = (entry.at + entry.duration) * beat
            if not start < end <= MAX_SCORE_SECONDS:
                raise ValueError(f"Use a score lasting up to {MAX_SCORE_SECONDS} seconds.")
            events.append(ScoreEvent(start, index, "on", address, pitch, entry.velocity))
            events.append(ScoreEvent(end, index, "off", address, pitch, entry.release_velocity))
            for point in entry.expression:
                check_expression(point.parameter, point.value)
                when = (entry.at + point.at) * beat
                if when >= end:
                    raise ValueError("Expression must occur before the note ends.")
                events.append(ScoreEvent(when, index, "expression", point.parameter, point.value))
            if len(events) > MAX_SCORE_EVENTS:
                raise ValueError(f"Use up to {MAX_SCORE_EVENTS} note and expression events.")
        except ValueError as exc:
            raise ValueError(f"Score note {index + 1}: {exc}") from exc
    order = {"off": 0, "on": 1, "expression": 2}
    events.sort(key=lambda event: (event.seconds, order[event.action]))
    count = 0
    for event in events:
        count += int(event.action == "on") - int(event.action == "off")
        if count > MAX_HELD:
            raise ValueError(f"Use up to {MAX_HELD} simultaneous notes.")
    return events
