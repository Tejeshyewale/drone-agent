"""Tests for the full-day default scenario: 11 frames, 09:00 to 00:30."""
from pathlib import Path

from drone_agent.events import Event, parse_scenario
from drone_agent.rules import evaluate, is_alert

SCENARIO = Path(__file__).resolve().parents[1] / "data" / "scenarios" / "full_day_patrol.json"
HOURS = {"main_gate": "22:00-05:00", "garage": "22:00-05:00",
         "driveway": "22:00-05:00", "perimeter": "22:00-05:00"}


def frames() -> list[Event]:
    return parse_scenario(SCENARIO)


def test_frame_count_and_time_range() -> None:
    events = frames()
    assert 10 <= len(events) <= 12
    assert events[0].ts_start == "2026-12-29T09:00:00"
    assert events[-1].ts_start == "2026-12-30T00:30:00"


def test_covers_all_five_expected_features() -> None:
    events = frames()
    texts = [e.description for e in events]
    assert any("delivery" in t for t in texts)                       # delivery
    f150 = [e for e in events if e.attributes.get("model") == "ford f150"]
    assert len(f150) == 2 and f150[0].attributes == f150[1].attributes  # F150 twice
    garage = [e for e in events if e.zone == "garage"]
    assert any(e.gap_before_s == 180 for e in garage)                # 3 min gap
    assert any(e.confidence < 0.50 for e in events)                  # blurry
    assert any(e.ts_start[11:16] == "00:10" and e.zone == "main_gate"
               for e in events)                                      # night intrusion


def test_rules_fire_for_each_feature() -> None:
    alerts = evaluate(frames(), HOURS)
    rules = {a.rule for a in alerts}
    assert "restricted_zone" in rules       # delivery and other allowed-hours logs
    assert "visit" in rules                 # F150 entered twice
    assert "loiter" in rules                # 3 min gap -> re-check, not loitering
    assert "night_intrusion" in rules       # 00:10 at main gate
    assert "low_confidence" in rules        # 0.30 blurry detection
    loiter = next(a for a in alerts if a.rule == "loiter")
    assert loiter.action.startswith("Re-check") and "stayed" not in loiter.reason


def test_night_alerts_are_critical_and_blurry_goes_to_review() -> None:
    alerts = evaluate(frames(), HOURS)
    night = [a for a in alerts if a.rule == "night_intrusion"]
    assert night and all(is_alert(a) and a.severity == "critical" for a in night)
    review = [a for a in alerts if a.rule == "low_confidence"]
    assert review and all(a.severity == "review" for a in review)


def test_every_zone_is_observed_and_gaps_are_recorded() -> None:
    events = frames()
    assert {e.zone for e in events} == {"main_gate", "garage", "driveway", "perimeter"}
    assert any(e.gap_before_s > 120 for e in events)  # real unobserved stretches exist
