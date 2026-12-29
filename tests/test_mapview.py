"""Tests for mapview.py: schematic, zone status, last seen, drone position."""
from drone_agent.events import Event, parse_scenario
from drone_agent.mapview import drone_position, last_seen, property_svg, zone_state
from drone_agent.rules import evaluate, load_zone_hours

FULL_DAY = "data/scenarios/full_day_patrol.json"


def make_event(frame_id: str, ts: str, zone: str = "garage",
               lat: float = 51.5065, lon: float = -0.1274) -> Event:
    return Event(
        frame_id=frame_id, ts_start=ts, ts_end=ts, drone_id="drone-1",
        zone=zone, entity_id="", label="person", activity="unknown",
        attributes={}, description=frame_id, confidence=0.9,
        lat=lat, lon=lon, alt_m=40.0, observed=1, gap_before_s=0, source="rule",
    )


def test_last_seen_reports_minutes_and_never() -> None:
    events = [make_event("f1", "2026-12-29T14:00:00")]
    assert last_seen(events, "garage", "2026-12-29T14:00:00") == "just now"
    assert last_seen(events, "garage", "2026-12-29T14:03:00") == "3 min ago"
    assert last_seen(events, "main_gate", "2026-12-29T14:03:00") == "never observed"


def test_zone_state_priority_and_observed_window() -> None:
    events = [make_event("f1", "2026-12-29T14:00:00")]
    now = "2026-12-29T14:00:10"
    assert zone_state(events, "garage", now, []) == "observed"      # within 30 s
    assert zone_state(events, "garage", "2026-12-29T14:00:31", []) == "unobserved"
    assert zone_state(events, "main_gate", now, []) == "never"
    alerts = evaluate(events, load_zone_hours())
    assert zone_state(events, "garage", now, alerts) in {"observed", "alert"}


def test_zone_state_prefers_alert_over_review_and_observed() -> None:
    from drone_agent.alerts import Alert
    critical = Alert("night_intrusion", "critical", "r", ("f1",), (0,), "a",
                     "garage", "2026-12-29T23:00:00")
    review = Alert("low_confidence", "review", "r", ("f2",), (0,), "a",
                   "driveway", "2026-12-29T23:00:00")
    assert zone_state([], "garage", "2026-12-29T23:00:00", [critical, review]) == "alert"
    assert zone_state([], "driveway", "2026-12-29T23:00:00", [review]) == "review"


def test_drone_position_follows_latest_telemetry() -> None:
    events = [make_event("f1", "2026-12-29T14:00:00", lat=51.50, lon=-0.13),
              make_event("f2", "2026-12-29T14:01:00", lat=51.52, lon=-0.11)]
    assert drone_position(events, "2026-12-29T13:59:00") is None
    before = drone_position(events, "2026-12-29T14:00:30")
    after = drone_position(events, "2026-12-29T14:02:00")
    assert before != after  # the marker moves as the replay advances
    assert drone_position([], "2026-12-29T14:00:00") is None


def test_property_svg_contains_zones_status_and_last_seen() -> None:
    events = parse_scenario(FULL_DAY)
    alerts = evaluate(events, load_zone_hours())
    now = events[-1].ts_start
    svg = property_svg(events, now, alerts)
    for zone in ("MAIN GATE", "GARAGE", "DRIVEWAY", "PERIMETER"):
        assert zone in svg
    assert "last seen" in svg
    assert "drone-1" in svg
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert any(state in svg for state in ("OBSERVED", "UNOBSERVED", "ALERT", "NEVER"))


def test_property_svg_without_telemetry_says_so() -> None:
    svg = property_svg([], "2026-12-29T14:00:00", [])
    assert "no telemetry yet" in svg
    assert "NEVER" in svg and "last seen never observed" in svg
