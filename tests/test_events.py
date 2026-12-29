"""Tests for events.py: keyword parsing, validation, and scenario ingest."""
import json
from dataclasses import replace
from pathlib import Path

import pytest

from drone_agent.events import Event, parse_scenario, validate

SCENARIOS_DIR = Path(__file__).resolve().parents[1] / "data" / "scenarios"
SCENARIO_FILES: list[Path] = sorted(SCENARIOS_DIR.glob("*.json"))


def test_five_scenarios_exist() -> None:
    assert len(SCENARIO_FILES) == 5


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
