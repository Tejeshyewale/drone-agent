"""Memory vs single-frame baseline: honest false/missed alert comparison.

Ground truth lives in config/expected_alerts.json (authored from PLAN.md).
Both systems are run live over the same events; nothing is hardcoded here.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from drone_agent.alerts import Alert
from drone_agent.events import Event
from drone_agent.rules import evaluate

EXPECTED_PATH = Path(__file__).resolve().parents[1] / "config" / "expected_alerts.json"


def expected_rules(scenario: str, path: Path | None = None) -> set[str] | None:
    """Rules a correct analyst must report for this scenario; None = no truth yet."""
    data = json.loads((path or EXPECTED_PATH).read_text(encoding="utf-8"))
    if scenario not in data:
        return None
    return set(data[scenario])


def single_frame_alerts(events: list[Event]) -> list[Alert]:
    """No-memory baseline: each frame is judged on its own, in isolation."""
    out: list[Alert] = []
    for event in events:
        out += evaluate([event])
    return out


def rule_set(alerts: list[Alert]) -> set[str]:
    return {alert.rule for alert in alerts}


@dataclass(frozen=True)
class Side:
    raised: tuple[str, ...]
    false: tuple[str, ...]   # raised but not expected
    missed: tuple[str, ...]  # expected but not raised

    @property
    def correct(self) -> int:
        return len(self.raised) - len(self.false)


@dataclass(frozen=True)
class Comparison:
    scenario: str
    expected: tuple[str, ...]
    agent: Side
    baseline: Side
    verdict: str  # tie | agent ahead | baseline ahead | no ground truth


def _side(raised: set[str], expected: set[str]) -> Side:
    return Side(tuple(sorted(raised)), tuple(sorted(raised - expected)),
                tuple(sorted(expected - raised)))


def compare_scenario(scenario: str, events: list[Event]) -> Comparison:
    """Run the agent (with memory) and the baseline (frame by frame) live."""
    agent = rule_set(evaluate(events))
    baseline = rule_set(single_frame_alerts(events))
    expected = expected_rules(scenario)
    if expected is None:
        return Comparison(scenario, (), _side(agent, set()), _side(baseline, set()),
                          "no ground truth")
    agent_side = _side(agent, expected)
    baseline_side = _side(baseline, expected)
    agent_score = (len(agent_side.false), len(agent_side.missed))
    baseline_score = (len(baseline_side.false), len(baseline_side.missed))
    if agent_score == baseline_score:
        verdict = "tie"
    elif agent_score < baseline_score:
        verdict = "agent ahead"
    else:
        verdict = "baseline ahead"
    return Comparison(scenario, tuple(sorted(expected)), agent_side, baseline_side, verdict)
