"""Tests for baseline.py: memory vs single-frame, false and missed alerts."""
import json
from pathlib import Path

from drone_agent.baseline import (compare_scenario, expected_rules, rule_set,
                                  single_frame_alerts)
from drone_agent.events import parse_scenario

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ROOT / "data" / "scenarios"


def scenario(name: str):
    return parse_scenario(SCENARIOS / f"{name}.json")


def test_ground_truth_file_covers_every_scenario() -> None:
    data = json.loads((ROOT / "config" / "expected_alerts.json").read_text(encoding="utf-8"))
    names = {path.stem for path in SCENARIOS.glob("*.json")}
    assert set(data) == names
    assert expected_rules("person_main_gate_night") == {"night_intrusion"}
    assert expected_rules("no_such_scenario") is None


def test_baseline_judges_each_frame_alone() -> None:
    truck = rule_set(single_frame_alerts(scenario("truck_enters_twice")))
    assert "visit" not in truck          # needs two frames, invisible to the baseline
    assert "restricted_zone" in truck
    gap = rule_set(single_frame_alerts(scenario("person_gap_three_min")))
    assert "loiter" not in gap           # a single frame cannot span 120 s


def test_agent_catches_what_the_baseline_misses() -> None:
    cmp = compare_scenario("person_gap_three_min", scenario("person_gap_three_min"))
    assert cmp.verdict == "agent ahead"
    assert cmp.agent.missed == () and cmp.agent.false == ()
    assert cmp.baseline.missed == ("loiter",)


def test_honest_ties_where_both_systems_agree() -> None:
    for name in ("person_main_gate_night", "delivery_driver_noon",
                 "blurry_night_detection"):
        cmp = compare_scenario(name, scenario(name))
        assert cmp.verdict == "tie", name
        assert cmp.agent.false == () and cmp.agent.missed == (), name
        assert cmp.baseline.false == () and cmp.baseline.missed == (), name


def test_full_day_comparison_is_computed_from_live_runs() -> None:
    cmp = compare_scenario("full_day_patrol", scenario("full_day_patrol"))
    assert set(cmp.expected) == {"restricted_zone", "visit", "loiter",
                                 "night_intrusion", "low_confidence", "observation_loss"}
    assert cmp.agent.false == () and cmp.agent.missed == ()
    assert set(cmp.baseline.missed) == {"visit", "loiter"}
    assert cmp.verdict == "agent ahead"
    assert cmp.agent.correct == 6 and cmp.baseline.correct == 4


def test_missing_ground_truth_is_reported_not_invented() -> None:
    cmp = compare_scenario("mystery", scenario("truck_enters_twice"))
    assert cmp.verdict == "no ground truth"
    assert cmp.expected == ()
