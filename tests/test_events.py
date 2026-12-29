"""Tests for events.py: keyword parsing, validation, and scenario ingest."""
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from drone_agent.events import Event, parse_scenario, validate

SCENARIOS_DIR = Path(__file__).resolve().parents[1] / "data" / "scenarios"
SCENARIO_FILES: list[Path] = sorted(SCENARIOS_DIR.glob("*.json"))


def test_five_original_scenarios_plus_full_day_exist() -> None:
    names = {path.stem for path in SCENARIO_FILES}
    assert {"person_main_gate_night", "delivery_driver_noon", "truck_enters_twice",
            "person_gap_three_min", "blurry_night_detection"} <= names
    assert "full_day_patrol" in names  # new default: 11 frames, 09:00-00:30
    assert len(SCENARIO_FILES) == 6


def test_all_scenarios_parse_with_no_missing_values() -> None:
    for path in SCENARIO_FILES:
        events = parse_scenario(path)
        assert events, path.name
        for ev in events:
            assert all(value is not None for value in ev.__dict__.values()), path.name


def test_expected_is_left_empty_in_every_scenario() -> None:
    for path in SCENARIO_FILES:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["expected"] == {}, path.name


def test_person_at_main_gate_0001() -> None:
    events = parse_scenario(SCENARIOS_DIR / "person_main_gate_night.json")
    assert len(events) == 1
    ev = events[0]
    assert ev.label == "person"
    assert ev.zone == "main_gate"
    assert ev.ts_start == "2026-12-29T00:01:00"
    assert ev.activity == "standing"
    assert ev.gap_before_s == 0


def test_delivery_driver_at_noon() -> None:
    ev = parse_scenario(SCENARIOS_DIR / "delivery_driver_noon.json")[0]
    assert ev.label == "person"
    assert ev.zone == "main_gate"
    assert ev.activity == "delivering"
    assert ev.ts_start == "2026-12-29T12:30:00"


def test_same_blue_ford_f150_enters_twice() -> None:
    events = parse_scenario(SCENARIOS_DIR / "truck_enters_twice.json")
    assert len(events) == 2
    first, second = events
    assert first.label == second.label == "vehicle"
    assert first.zone == second.zone == "driveway"
    assert first.attributes == second.attributes == {"colour": "blue", "model": "ford f150"}
    assert first.ts_start != second.ts_start


def test_zone_unobserved_three_minutes() -> None:
    events = parse_scenario(SCENARIOS_DIR / "person_gap_three_min.json")
    assert len(events) == 2
    assert events[0].gap_before_s == 0
    assert events[1].gap_before_s == 180


def test_blurry_night_detection_low_confidence() -> None:
    ev = parse_scenario(SCENARIOS_DIR / "blurry_night_detection.json")[0]
    assert ev.confidence == 0.3
    assert ev.label == "person"
    assert ev.zone == "garage"
    assert ev.ts_start == "2026-12-29T23:47:00"


def test_validate_rejects_confidence_above_one() -> None:
    events = parse_scenario(SCENARIOS_DIR / "person_main_gate_night.json")
    with pytest.raises(ValueError):
        validate(replace(events[0], confidence=1.5))


def test_validate_rejects_unknown_zone() -> None:
    events = parse_scenario(SCENARIOS_DIR / "person_main_gate_night.json")
    with pytest.raises(ValueError):
        validate(replace(events[0], zone="shed"))


def _write_scenario(tmp_path: Path, name: str, frames: list[dict[str, Any]]) -> Path:
    data = {"scenario": name, "date": "2026-12-29", "expected": {}, "frames": frames}
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_frame_with_several_objects_yields_one_event_each(tmp_path: Path) -> None:
    path = _write_scenario(
        tmp_path,
        "two_objects",
        [{
            "frame_id": "m-f1",
            "ts": "2026-12-29T10:00:00",
            "text": "person at garage; blue ford f150 entering driveway",
            "confidence": 0.88,
            "telemetry": {"drone_id": "drone-1", "lat": 51.5065, "lon": -0.1274, "alt_m": 30.0},
        }],
    )
    events = parse_scenario(path)
    assert len(events) == 2
    person, vehicle = events
    assert person.frame_id == vehicle.frame_id == "m-f1"
    assert person.label == "person"
    assert person.attributes == {}
    assert vehicle.label == "vehicle"
    assert vehicle.attributes == {"colour": "blue", "model": "ford f150"}


def test_zone_comes_from_telemetry_text_is_fallback(tmp_path: Path) -> None:
    telemetry: dict[str, Any] = {"drone_id": "drone-1", "lat": 51.5065, "lon": -0.1274, "alt_m": 30.0}
    with_zone = _write_scenario(
        tmp_path,
        "telemetry_zone",
        [{
            "frame_id": "z-f1",
            "ts": "2026-12-29T10:00:00",
            "text": "person standing at main_gate",
            "confidence": 0.9,
            "telemetry": {**telemetry, "zone": "garage"},
        }],
    )
    assert parse_scenario(with_zone)[0].zone == "garage"  # telemetry wins over text

    text_zone = _write_scenario(
        tmp_path,
        "text_zone",
        [{
            "frame_id": "z-f2",
            "ts": "2026-12-29T10:05:00",
            "text": "person at driveway",
            "confidence": 0.9,
            "telemetry": telemetry,
        }],
    )
    assert parse_scenario(text_zone)[0].zone == "driveway"  # fallback to text


def test_object_keywords_split_not_punctuation(tmp_path: Path) -> None:
    path = _write_scenario(
        tmp_path,
        "keyword_split",
        [{
            "frame_id": "k-f1",
            "ts": "2026-12-29T10:10:00",
            "text": "person near blue truck",
            "confidence": 0.9,
            "telemetry": {"drone_id": "drone-1", "zone": "driveway",
                          "lat": 51.5065, "lon": -0.1274, "alt_m": 30.0},
        }],
    )
    events = parse_scenario(path)
    assert len(events) == 2
    person, truck = events
    assert person.label == "person"
    assert person.attributes == {}
    assert truck.label == "vehicle"
    assert truck.attributes == {"colour": "blue"}  # blue belongs to the truck only


def test_comma_inside_one_object_stays_one_event(tmp_path: Path) -> None:
    path = _write_scenario(
        tmp_path,
        "comma_object",
        [{
            "frame_id": "k-f2",
            "ts": "2026-12-29T10:15:00",
            "text": "blue Ford F150, parked at garage",
            "confidence": 0.88,
            "telemetry": {"drone_id": "drone-1", "zone": "garage",
                          "lat": 51.5065, "lon": -0.1274, "alt_m": 30.0},
        }],
    )
    events = parse_scenario(path)
    assert len(events) == 1  # the comma does not split the truck from its attributes
    assert events[0].label == "vehicle"
    assert events[0].attributes == {"colour": "blue", "model": "ford f150"}
