"""Tests for report.py: the downloadable Markdown incident report."""
from drone_agent.events import parse_scenario
from drone_agent.queue import Decision
from drone_agent.report import incident_report, report_filename
from drone_agent.rules import evaluate, load_zone_hours

FULL_DAY = "data/scenarios/full_day_patrol.json"


def test_report_contains_summary_alerts_gaps_and_decisions() -> None:
    events = parse_scenario(FULL_DAY)
    alerts = evaluate(events, load_zone_hours())
    decisions = [Decision("night_intrusion:main_gate:2026-12-30T00:10:00:s6-f10",
                          "confirmed", "2026-12-30T00:12:00",
                          "critical night intrusion at main_gate 00:10")]
    text = incident_report(events, alerts, decisions)
    assert text.startswith("# Drone incident report")
    assert "**Day:** 2026-12-29" in text
    assert "## Summary" in text and "## Alerts" in text
    assert "## Unobserved stretches" in text and "## Operator decisions" in text
    assert "night_intrusion" in text and "s6-f10" in text      # alert evidence
    assert "confirmed" in text and "critical night intrusion" in text
    assert "re-check" in text                                  # gap language
    assert "never read them as continuous presence" in text    # the disclaimer


def test_report_lists_every_alert_with_evidence_and_action() -> None:
    events = parse_scenario(FULL_DAY)
    alerts = evaluate(events, load_zone_hours())
    text = incident_report(events, alerts)
    for alert in alerts:
        assert alert.rule in text
        assert alert.evidence[0] in text or alert.zone in text
    assert "Fly to" in text or "Re-check required" in text


def test_empty_report_is_honest() -> None:
    text = incident_report([], [], [])
    assert "No frames are indexed" in text
    assert report_filename("") == "incident_report_empty.md"
    assert report_filename("2026-12-29") == "incident_report_2026-12-29.md"


def test_report_without_decisions_says_so() -> None:
    events = parse_scenario(FULL_DAY)
    text = incident_report(events, evaluate(events, load_zone_hours()))
    assert "No tasks were confirmed or dismissed." in text
