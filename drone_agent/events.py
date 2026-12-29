"""Event dataclass, validation, and keyword parsing of frame text."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

ZONES: tuple[str, ...] = ("main_gate", "garage", "driveway", "perimeter")
LABELS: tuple[str, ...] = ("person", "vehicle", "unknown")
SOURCES: tuple[str, ...] = ("rule", "llm")

PERSON_WORDS: tuple[str, ...] = (
    "person", "people", "pedestrian", "driver", "guard", "intruder", "man", "woman",
)
VEHICLE_WORDS: tuple[str, ...] = (
    "car", "truck", "van", "vehicle", "suv", "ford", "toyota", "honda", "f150", "f-150",
)
COLOURS: tuple[str, ...] = (
    "blue", "red", "black", "white", "silver", "green", "yellow", "grey", "gray",
)
MAKES: tuple[str, ...] = ("ford", "toyota", "honda", "chevrolet")
MODELS: tuple[str, ...] = ("f150", "f-150", "corolla", "civic", "transit")
ACTIVITY_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bdeliver", "delivering"),
    (r"\bwalk", "walking"),
    (r"\bstand", "standing"),
    (r"\benter", "entering"),
    (r"\bpark", "parked"),
    (r"\bdriv(e|es|ing)\b", "driving"),
    (r"\bloiter", "loitering"),
)
OBJECT_RE: re.Pattern[str] = re.compile("|".join(rf"\b{word}\b" for word in PERSON_WORDS + VEHICLE_WORDS))


@dataclass
class Event:
    """One observation of one frame; the unit stored in SQLite."""

    frame_id: str
    ts_start: str
    ts_end: str
    drone_id: str
    zone: str
    entity_id: str  # assigned by the matcher (step 3): person-1, vehicle-1
    label: str
    activity: str
    attributes: dict[str, str]
    description: str
    confidence: float
    lat: float
    lon: float
    alt_m: float
    observed: int
    gap_before_s: int
    source: str
    event_id: int = 0


def validate(ev: Event) -> Event:
    """Raise ValueError on a missing or out-of-range field; else return the event."""
    if not ev.frame_id or not ev.drone_id:
        raise ValueError("frame_id and drone_id are required")
    if ev.zone not in ZONES:
        raise ValueError(f"unknown zone: {ev.zone!r}")
    if ev.label not in LABELS:
        raise ValueError(f"unknown label: {ev.label!r}")
    if ev.source not in SOURCES:
        raise ValueError(f"unknown source: {ev.source!r}")
    if not 0.0 <= ev.confidence <= 1.0:
        raise ValueError(f"confidence out of range: {ev.confidence}")
    if ev.observed not in (0, 1):
        raise ValueError(f"observed must be 0 or 1: {ev.observed}")
    if ev.gap_before_s < 0:
        raise ValueError(f"gap_before_s must be >= 0: {ev.gap_before_s}")
    if not -90.0 <= ev.lat <= 90.0 or not -180.0 <= ev.lon <= 180.0:
        raise ValueError("lat/lon out of range")
    if ev.alt_m < 0:
        raise ValueError(f"alt_m must be >= 0: {ev.alt_m}")
    if datetime.fromisoformat(ev.ts_end) < datetime.fromisoformat(ev.ts_start):
        raise ValueError("ts_end is before ts_start")
    return ev


def _find_word(text: str, words: tuple[str, ...]) -> str | None:
    for word in words:
        if re.search(rf"\b{word}\b", text):
            return word
    return None


def parse_label(text: str) -> str:
    low = text.lower()
    if _find_word(low, PERSON_WORDS):
        return "person"
    if _find_word(low, VEHICLE_WORDS):
        return "vehicle"
    return "unknown"


def parse_zone(text: str) -> str:
    low = text.lower()
    for zone in ZONES:
        if zone in low or zone.replace("_", " ") in low:
            return zone
    return ""


def parse_activity(text: str) -> str:
    low = text.lower()
    for pattern, name in ACTIVITY_PATTERNS:
        if re.search(pattern, low):
            return name
    return "unknown"


def parse_attributes(text: str) -> dict[str, str]:
    low = text.lower()
    attrs: dict[str, str] = {}
    colour = _find_word(low, COLOURS)
    if colour:
        attrs["colour"] = colour
    make = _find_word(low, MAKES)
    model = _find_word(low, MODELS)
    if make and model:
        attrs["model"] = f"{make} {model}"
    elif make or model:
        attrs["model"] = make or model
    return attrs


def frame_zone(frame: dict[str, Any], text: str) -> str:
    """Zone from the telemetry location; frame text is only a fallback."""
    zone = str(frame.get("telemetry", {}).get("zone", "")).strip().lower()
    return zone or parse_zone(text)


def frame_texts(frame: dict[str, Any]) -> list[str]:
    """One entry per object keyword in the frame; words between two objects
    belong to the next one, trailing words to the last."""
    text = str(frame["text"]).strip()
    spans: list[tuple[int, int, str]] = []
    for match in OBJECT_RE.finditer(text.lower()):
        start, end, word = match.start(), match.end(), match.group()
        if spans and not re.search(r"\w", text[spans[-1][1]:start]) and (
                word in MAKES + MODELS or spans[-1][2] in MAKES + MODELS):
            spans[-1] = (spans[-1][0], end, word)
        else:
            spans.append((start, end, word))
    spans = spans or [(0, len(text), "")]
    cuts = [0] + [end for _, end, _ in spans[:-1]]
    segments = [text[a:b].strip() for a, b in zip(cuts, cuts[1:] + [len(text)])]
    return [segment for segment in segments if segment]


def _frame_to_event(frame: dict[str, Any], text: str, zone: str, gap_before_s: int) -> Event:
    telemetry = frame["telemetry"]
    ts = str(frame["ts"])
    return validate(
        Event(
            frame_id=str(frame["frame_id"]),
            ts_start=ts,
            ts_end=ts,
            drone_id=str(telemetry["drone_id"]),
            zone=zone,
            entity_id="",  # the matcher (step 3) assigns person-1 / vehicle-1
            label=parse_label(text),
            activity=parse_activity(text),
            attributes=parse_attributes(text),
            description=text,
            confidence=float(frame["confidence"]),
            lat=float(telemetry["lat"]),
            lon=float(telemetry["lon"]),
            alt_m=float(telemetry["alt_m"]),
            observed=1,
            gap_before_s=gap_before_s,
            source="rule",
        )
    )


def parse_scenario(path: str | Path) -> list[Event]:
    """Parse one JSON scenario into validated events: one event per object in a
    frame, zone from telemetry (text is only a fallback), gap = seconds since
    the previous frame of the same zone, even if telemetry continued."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    frames = sorted(data["frames"], key=lambda f: str(f["ts"]))
    last_seen: dict[str, datetime] = {}
    events: list[Event] = []
    for frame in frames:
        zone = frame_zone(frame, str(frame["text"]))
        ts = datetime.fromisoformat(str(frame["ts"]))
        gap = 0 if zone not in last_seen else int((ts - last_seen[zone]).total_seconds())
        for text in frame_texts(frame):
            events.append(_frame_to_event(frame, text, zone, gap))
        last_seen[zone] = ts
    return events
