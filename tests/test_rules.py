"""Tests for rules.py: the five expected outcomes plus threshold boundaries."""
from datetime import datetime, timedelta
from pathlib import Path

from drone_agent.alerts import alert_title
from drone_agent.events import Event, parse_scenario
from drone_agent.memory import build_memory
from drone_agent.rules import (evaluate, is_alert, is_restricted, load_zone_hours,
                               loiter, low_confidence, night_intrusion,
                               observation_loss, restricted_zone, visits)

SCENARIOS = Path(__file__).resolve().parents[1] / "data" / "scenarios"
HOURS = {"main_gate": "22:00-05:00", "garage": "22:00-05:00",
         "driveway": "22:00-05:00", "perimeter": "22:00-05:00"}


def make_event(frame_id: str, ts: str, label: str = "person", zone: str = "garage",
               attributes: dict[str, str] | None = None, confidence: float = 0.9,
               gap: int = 0) -> Event:
    return Event(
        frame_id=frame_id, ts_start=ts, ts_end=ts, drone_id="drone-1",
        zone=zone, entity_id="", label=label, activity="unknown",
        attributes=attributes or {}, description=frame_id,
        confidence=confidence, lat=51.5, lon=-0.12, alt_m=30.0,
        observed=1, gap_before_s=gap, source="rule",
    )


def scenario(name: str) -> list[Event]:
    return parse_scenario(SCENARIOS / f"{name}.json")


def assigned(*events: Event) -> list[Event]:
    return build_memory(list(events)).events


def base(offset: int) -> str:
    return (datetime(2026, 12, 29, 12, 0, 0) + timedelta(seconds=offset)).isoformat()


# --- the five expected outcomes ------------------------------------------

def test_person_at_main_gate_0001_alerts_immediately() -> None:
    alerts = evaluate(scenario("person_main_gate_night"), HOURS)
    night = [a for a in alerts if a.rule == "night_intrusion"]
    assert len(night) == 1 and is_alert(night[0])
    assert night[0].severity == "critical"
    assert night[0].evidence == ("s1-f1",) and night[0].gaps == (0,)
    assert "restricted hours" in night[0].reason
    assert night[0].action


def test_noon_delivery_is_logged_only() -> None:
    alerts = evaluate(scenario("delivery_driver_noon"), HOURS)
    assert alerts, "the delivery should still be logged"
    assert all(a.severity == "info" for a in alerts)
    assert not any(is_alert(a) for a in alerts)
    assert any("logged only" in a.reason for a in alerts)


def test_same_blue_f150_twice_is_visit_2_without_an_alert() -> None:
    alerts = evaluate(scenario("truck_enters_twice"), HOURS)
    assert not any(is_alert(a) for a in alerts)
    visits_seen = [a for a in alerts if a.rule == "visit"]
    assert len(visits_seen) == 1
    assert "visit 2" in visits_seen[0].reason
    assert visits_seen[0].severity == "info"


def test_three_minutes_unobserved_never_loiters() -> None:
    alerts = evaluate(scenario("person_gap_three_min"), HOURS)
    assert not any("stayed" in a.reason for a in alerts)  # never a loiter claim
    rechecks = [a for a in alerts if a.action.startswith("Re-check")]
    assert rechecks, "a re-check must be recommended instead"
    assert "unobserved for 180 s" in rechecks[0].reason
    assert "loiter" not in rechecks[0].action.lower()


def test_night_rule_still_applies_across_the_gap() -> None:
    night_events = [
        Event(**{**e.__dict__,
                 "ts_start": e.ts_start.replace("T14:", "T23:"),
                 "ts_end": e.ts_end.replace("T14:", "T23:")})
        for e in scenario("person_gap_three_min")
    ]
    alerts = evaluate(night_events, HOURS)
    assert any(a.rule == "night_intrusion" and is_alert(a) for a in alerts)
    assert any(a.action.startswith("Re-check") for a in alerts)
    assert not any("stayed" in a.reason for a in alerts)


def test_blurry_night_detection_goes_to_review_not_alert() -> None:
    alerts = evaluate(scenario("blurry_night_detection"), HOURS)
    assert not any(is_alert(a) for a in alerts)
    reviews = [a for a in alerts if a.severity == "review"]
    assert len(reviews) == 1 and reviews[0].rule == "low_confidence"
    assert reviews[0].evidence == ("s5-f1",)
    assert "0.30" in reviews[0].reason


def test_every_alert_carries_reason_evidence_gaps_and_action() -> None:
    events: list[Event] = []
    for path in sorted(SCENARIOS.glob("*.json")):
        events += parse_scenario(path)
    for alert in evaluate(events, HOURS):
        assert alert.severity in ("critical", "warning", "review", "info")
        assert alert.reason and alert.action
        assert alert.evidence and len(alert.evidence) == len(alert.gaps)
        assert all(gap >= 0 for gap in alert.gaps)
        assert alert.zone and alert.ts


# --- thresholds -----------------------------------------------------------

def test_config_file_restricts_every_zone_2200_to_0500() -> None:
    hours = load_zone_hours()
    assert set(hours) == {"main_gate", "garage", "driveway", "perimeter"}
    assert all(value == "22:00-05:00" for value in hours.values())


def test_night_intrusion_time_and_confidence_boundaries() -> None:
    hours = {"garage": "22:00-05:00"}
    def person(ts: str, confidence: float = 0.9) -> list[Event]:
        return assigned(make_event("f1", ts, confidence=confidence))
    assert night_intrusion(person("2026-12-29T21:59:00"), hours) == []
    assert len(night_intrusion(person("2026-12-29T22:00:00"), hours)) == 1
    assert len(night_intrusion(person("2026-12-30T04:59:00"), hours)) == 1
    assert night_intrusion(person("2026-12-30T05:00:00"), hours) == []
    assert night_intrusion(person("2026-12-29T23:47:00", 0.49), hours) == []
    assert len(night_intrusion(person("2026-12-29T23:47:00", 0.50), hours)) == 1
    assert is_restricted("2026-12-29T23:47:00", "22:00-05:00")
    assert not is_restricted("2026-12-29T12:30:00", "22:00-05:00")


def test_restricted_zone_needs_two_consecutive_observations() -> None:
    hours = {"garage": "22:00-05:00"}
    single = restricted_zone(assigned(make_event("f1", base(0))), hours)
    assert [a.severity for a in single] == ["info"]  # log only
    close = restricted_zone(
        assigned(make_event("f1", base(0)), make_event("f2", base(30))), hours)
    assert [a.severity for a in close] == ["warning"]  # boundary: gap 30 s
    apart = restricted_zone(
        assigned(make_event("f1", base(0)), make_event("f2", base(31))), hours)
    assert [a.severity for a in apart] == ["info", "info"]  # gap 31 s breaks it


def test_loiter_threshold_and_gap_downgrade() -> None:
    sustained = loiter(assigned(*(make_event(f"f{i}", base(i * 30))
                                 for i in range(5))))  # 0..120 s, gaps 30 s
    assert len(sustained) == 1 and sustained[0].rule == "loiter"
    assert "stayed" in sustained[0].reason
    assert loiter(assigned(*(make_event(f"f{i}", base(i * 30))
                            for i in range(4)))) == []  # 90 s < 120 s
    gapped = loiter(assigned(make_event("f1", base(0)), make_event("f2", base(180))))
    assert len(gapped) == 1
    assert gapped[0].action.startswith("Re-check required")
    assert "stayed" not in gapped[0].reason
    assert "loiter" not in gapped[0].action.lower()


def test_visits_boundary_logs_visit_2_but_never_alerts() -> None:
    attrs = {"colour": "blue", "model": "ford f150"}
    def car(offset: int, frame_id: str) -> Event:
        return make_event(frame_id, base(offset), label="vehicle",
                          zone="driveway", attributes=attrs)
    same = visits(assigned(car(0, "c1"), car(300, "c2")))
    assert same == []  # exactly 300 s is still one visit
    returned = visits(assigned(car(0, "c1"), car(301, "c2")))
    assert len(returned) == 1
    assert "visit 2" in returned[0].reason
    assert returned[0].severity == "info" and not is_alert(returned[0])


def test_low_confidence_review_threshold() -> None:
    weak = low_confidence(assigned(make_event("w1", base(0), confidence=0.49)))
    assert len(weak) == 1 and weak[0].severity == "review"
    assert low_confidence(assigned(make_event("w1", base(0), confidence=0.50))) == []


def test_observation_loss_needs_an_open_alert() -> None:
    events = assigned(make_event("n1", "2026-12-30T00:01:00"),
                      make_event("n2", "2026-12-30T00:04:00", gap=180))
    prior = night_intrusion(events, {"garage": "22:00-05:00"})
    assert prior, "the night alert should be open"
    loss = observation_loss(events, prior, set())
    assert len(loss) == 1
    assert loss[0].action.startswith("Re-check required")
    assert observation_loss(events, [], set()) == []  # no open alert -> silent
    assert observation_loss(events, prior, {events[0].entity_id}) == []  # already re-checked


def test_unobserved_gap_case_is_titled_recheck_not_loiter() -> None:
    gapped = loiter(assigned(make_event("f1", base(0)), make_event("f2", base(180))))
    assert gapped and gapped[0].rule == "loiter"  # the rule itself is unchanged
    assert alert_title(gapped[0]) == "re-check required"
    sustained = loiter(assigned(*(make_event(f"f{i}", base(i * 30)) for i in range(5))))
    assert alert_title(sustained[0]) == "loiter"
    night = night_intrusion(assigned(make_event("n1", "2026-12-30T00:01:00")),
                            {"garage": "22:00-05:00"})
    assert alert_title(night[0]) == "night intrusion"
