"""Memory vs single-frame tab: run both systems live and show the differences."""
from __future__ import annotations

import streamlit as st

from drone_agent.baseline import Comparison, compare_scenario
from drone_agent.events import parse_scenario
from drone_agent.ui import SCENARIOS_DIR, empty_state


def _row(cmp: Comparison) -> dict[str, str]:
    return {
        "scenario": cmp.scenario,
        "expected": ", ".join(cmp.expected) or "-",
        "agent correct": str(cmp.agent.correct),
        "agent false": str(len(cmp.agent.false)),
        "agent missed": str(len(cmp.agent.missed)),
        "baseline correct": str(cmp.baseline.correct),
        "baseline false": str(len(cmp.baseline.false)),
        "baseline missed": str(len(cmp.baseline.missed)),
        "verdict": cmp.verdict,
    }


def _failures(cmp: Comparison) -> list[str]:
    lines: list[str] = []
    if cmp.agent.false:
        lines.append(f"agent raised unexpected rules: {', '.join(cmp.agent.false)}")
    if cmp.agent.missed:
        lines.append(f"agent missed expected rules: {', '.join(cmp.agent.missed)}")
    if cmp.baseline.false:
        lines.append(f"baseline raised unexpected rules: {', '.join(cmp.baseline.false)}")
    if cmp.baseline.missed:
        lines.append(f"baseline missed expected rules: {', '.join(cmp.baseline.missed)}")
    return lines


def render_comparison() -> None:
    paths = sorted(SCENARIOS_DIR.glob("*.json"))
    if not paths:
        st.markdown(empty_state("No scenarios found to compare."))
        return
    st.caption(
        "Both systems run live on every load: the agent uses cross-frame memory, the "
        "baseline judges each frame alone. Expected rules are authored from PLAN.md in "
        "config/expected_alerts.json - counts below are computed, never hardcoded.")
    comparisons = [compare_scenario(path.stem, parse_scenario(path)) for path in paths]
    st.dataframe([_row(cmp) for cmp in comparisons], width="stretch", hide_index=True)

    ties = [c for c in comparisons if c.verdict == "tie"]
    agent_false = sum(len(c.agent.false) for c in comparisons)
    agent_missed = sum(len(c.agent.missed) for c in comparisons)
    base_false = sum(len(c.baseline.false) for c in comparisons)
    base_missed = sum(len(c.baseline.missed) for c in comparisons)
    st.markdown(
        f"<div class='replay'>Ties: {len(ties)}/{len(comparisons)} scenarios &nbsp; "
        f"agent: {agent_false} false, {agent_missed} missed &nbsp; "
        f"baseline: {base_false} false, {base_missed} missed</div>",
        unsafe_allow_html=True)

    st.markdown("<div class='section-title'>Per-scenario detail</div>",
                unsafe_allow_html=True)
    for cmp in comparisons:
        failures = _failures(cmp)
        label = f"{cmp.scenario} - {cmp.verdict}"
        if failures:
            with st.expander(label):
                for line in failures:
                    st.markdown(f"- {line}")
                st.caption("Everything else matched the expected rules.")
        else:
            st.markdown(f"<div class='legend'>{label}</div>", unsafe_allow_html=True)
    if not any(_failures(c) for c in comparisons):
        st.caption("No false or missed alerts on either side - honest ties everywhere.")
