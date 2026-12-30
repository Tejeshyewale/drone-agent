"""Tests for details.py: rule rationale, evidence frames and gaps."""
from drone_agent.alerts import Alert
from drone_agent.details import RULE_WHY, details_markdown
from drone_agent.events import parse_scenario

FULL_DAY = "data/scenarios/full_day_patrol.json"


def sample_alert() -> Alert:
    return Alert(
        rule="night_intrusion", severity="critical",
        reason="Person seen in main_gate at 00:10, inside restricted hours 22:00-05:00.",
        evidence=("s6-f10",), gaps=(8100,),
        action="Fly to main_gate now and hold visual contact.",
        zone="main_gate", ts="2026-12-30T00:10:00", entity_id="person-1",
    )


def test_details_name_the_rule_and_why_with_thresholds() -> None:
    text = details_markdown(sample_alert(), parse_scenario(FULL_DAY))
    assert "**Rule that fired:** night_intrusion" in text
    assert "**Why:**" in text and "22:00-05:00" in text
    assert "0.50" in text            # confidence threshold spelled out
    assert "2 h 15 min" in text         # the gap is reported as a duration
    assert "Fly to main_gate" in text


def test_details_list_every_evidence_frame_with_its_gap() -> None:
    alert = Alert("loiter", "warning", "reason", ("s6-f4", "s6-f5"), (10800, 180),
                  "Re-check required", "garage", "2026-12-29T14:00:00")
    text = details_markdown(alert, parse_scenario(FULL_DAY))
    assert "s6-f4" in text and "s6-f5" in text
    assert "3 h 00 min" in text and "3 min" in text
    assert "0.88" in text  # confidence of s6-f4 comes from the index


def test_every_rule_has_a_rationale() -> None:
    for rule in ("night_intrusion", "restricted_zone", "loiter", "visit",
                 "observation_loss", "low_confidence", "matching"):
        assert rule in RULE_WHY and len(RULE_WHY[rule]) > 40


def test_missing_frames_degrade_to_a_clear_note() -> None:
    alert = Alert("visit", "info", "reason", ("ghost-frame",), (0,), "log", "garage",
                  "2026-12-29T14:00:00")
    text = details_markdown(alert, [])
    assert "not in the current index" in text
    assert "**Rule that fired:** visit" in text
