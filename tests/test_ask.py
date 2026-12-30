"""Tests for ask.py: answers come only from the indexed events."""
import json
from pathlib import Path

from drone_agent.ask import answer, db_facts, summarize
from drone_agent.events import Event, parse_scenario
from drone_agent.rules import evaluate

SCENARIOS = Path(__file__).resolve().parents[1] / "data" / "scenarios"
HOURS = {"main_gate": "22:00-05:00", "garage": "22:00-05:00",
         "driveway": "22:00-05:00", "perimeter": "22:00-05:00"}


def load(*names: str) -> list[Event]:
    events: list[Event] = []
    for name in names:
        events += parse_scenario(SCENARIOS / f"{name}.json")
    return events


def test_summary_is_one_sentence_from_the_database() -> None:
    events = load("person_main_gate_night", "truck_enters_twice")
    text = summarize(events, evaluate(events, HOURS))
    assert text.count(".") == 1  # exactly one sentence
    assert "person" in text and "vehicle" in text
    assert "frames" in text and "2026-12-29" in text


def test_empty_database_answers_honestly() -> None:
    assert "empty" in answer("What objects were in the video?", [], [])
    assert "empty" in summarize([], [])


def test_sample_question_objects() -> None:
    events = load("person_main_gate_night", "truck_enters_twice")
    text = answer("What objects were in the video?", events, evaluate(events, HOURS))
    assert "person" in text and "vehicle" in text
    assert "observation" in text


def test_sample_question_truck_events() -> None:
    events = load("truck_enters_twice")
    text = answer("show all truck events", events, evaluate(events, HOURS))
    assert "truck" in text
    assert "driveway" in text
    assert "09:15" in text and "16:40" in text  # both visits, from the database


def test_gap_question_never_claims_presence() -> None:
    events = load("person_gap_three_min")
    text = answer("what did the drone miss?", events, evaluate(events, HOURS))
    assert "3 min unobserved" in text
    assert "re-check" in text
    assert "never assume presence" in text


def test_alert_question_reports_recorded_alerts() -> None:
    events = load("person_main_gate_night")
    text = answer("any alerts?", events, evaluate(events, HOURS))
    assert "critical" in text and "night" in text


def test_db_facts_is_json_with_events_and_alerts() -> None:
    events = load("blurry_night_detection")
    facts = json.loads(db_facts(events, evaluate(events, HOURS)))
    assert facts["events"][0]["frame"] == "s5-f1"
    assert facts["events"][0]["gap_before_s"] == 0
    assert facts["alerts"][0]["severity"] == "review"
    assert "summary" in facts


def test_answers_cite_frame_ids() -> None:
    truck = answer("show all truck events", load("truck_enters_twice"), [])
    assert "[frames:" in truck and "s3-f1" in truck and "s3-f2" in truck
    objects = answer("What objects were in the video?",
                     load("person_main_gate_night", "truck_enters_twice"), [])
    assert "[frames:" in objects and "s1-f1" in objects
    gap = answer("what did the drone miss?", load("person_gap_three_min"), [])
    assert "s4-f2" in gap  # the frame that came back after the gap
    events = load("person_main_gate_night")
    alerts = evaluate(events, HOURS)
    fired = answer("any alerts?", events, alerts)
    assert "s1-f1" in fired
    where = answer("where were the objects?", load("truck_enters_twice"), [])
    assert "s3-f1" in where
