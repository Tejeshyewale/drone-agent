"""Drone Security Analyst — Streamlit dashboard (dark security-operations UI).

Run with:  streamlit run streamlit_app.py
"""
from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from drone_agent import ask, store
from drone_agent.events import Event, parse_scenario
from drone_agent.memory import build_memory
from drone_agent.compare import render_comparison
from drone_agent.panels import render_queue, render_search, render_timeline
from drone_agent.report import incident_report, report_filename
from drone_agent.rules import evaluate
from drone_agent.ui import (DB_PATH, SCENARIOS_DIR, WIDE, inject_css,
                            render_kpis)
from drone_agent.views import do_replay, map_html, render_live


def ensure_db() -> None:
    """Create and seed drone_agent.db on first start (idempotent)."""
    if DB_PATH.exists() and store.query_by_time(DB_PATH, *WIDE):
        return
    events: list[Event] = []
    for path in sorted(SCENARIOS_DIR.glob("*.json")):
        events += parse_scenario(path)
    store.init_db(DB_PATH)
    store.insert_events(DB_PATH, build_memory(events).events)


def _llm_key() -> str:
    """Read the LLM key from st.secrets only; never from code or files here."""
    try:
        return str(st.secrets["OPENAI_API_KEY"])
    except Exception:
        return ""


EXAMPLES = ["What objects were in the video?", "show all truck events",
            "What did the drone miss?", "any alerts?", "where were the objects?"]


def render_ask() -> None:
    st.markdown("<div class='section-title'>Ask the Agent</div>", unsafe_allow_html=True)
    st.caption("Answers come only from the SQLite event index - never from guesses, "
               "and every answer cites its frames.")
    db_events = store.query_by_time(DB_PATH, *WIDE)
    alerts = evaluate(db_events)
    st.info(ask.summarize(db_events, alerts))
    st.markdown("<div class='section-title'>Example questions</div>", unsafe_allow_html=True)
    picked = None
    for column, example in zip(st.columns(len(EXAMPLES)), EXAMPLES):
        if column.button(example, key=f"example::{example}", width="stretch"):
            picked = example
    question = st.text_input("Question", key="ask_question",
                             placeholder="Type your own question...")
    asked = picked or (question if st.button("Ask", key="ask_btn") else "")
    if asked and asked.strip():
        key = _llm_key()
        mode = "LLM"
        try:
            reply = (ask.ask_llm(asked, db_events, alerts, key) if key
                     else ask.answer(asked, db_events, alerts))
        except Exception as exc:  # LLM failed -> labelled fallback, no traceback
            reply = ask.answer(asked, db_events, alerts)
            mode = f"rule-based fallback (LLM failed: {exc})"
        if not key:
            mode = "rule-based fallback (no OPENAI_API_KEY in st.secrets)"
        st.markdown(
            f"<div class='replay'>Asked: {html.escape(asked)}<br>"
            f"Answered by <b>{html.escape(mode)}</b></div>", unsafe_allow_html=True)
        st.markdown(f"<div class='reason'>{html.escape(reply)}</div>", unsafe_allow_html=True)


def render_about() -> None:
    st.markdown(
        """
**Mission** — a drone security analyst that turns frame + telemetry into a SQLite event
index, tracks what the drone observed across frames, and raises rule-based alerts.

**The differentiator** — the agent tracks what the drone did **NOT** observe. It never
claims continuous loitering across an unobserved gap; it recommends a re-check instead.

**How it works** — frame + telemetry → structured event → SQLite index → cross-frame
memory → rule-based alerts → this dashboard. LLM and vision come last.

**Rules** — night intrusion (person in a restricted zone 22:00–05:00 → immediate);
restricted zone (2 consecutive observations in allowed hours); loiter (≥120 s, gaps ≤30 s,
otherwise re-check); vehicle visits (log only); observation loss (>120 s unobserved →
re-check); low confidence (<0.50 → human review, no auto-alert).

**Stack** — Python, SQLite, Streamlit, pytest. No LangChain, no vector DB, no model training.
"""
    )


def main() -> None:
    st.set_page_config(page_title="Drone Security Analyst", layout="wide")
    inject_css()
    st.markdown(
        "<div class='hero'><h1>Drone Security Analyst</h1>"
        "<p>Rule-based monitoring that reports gaps in observation, not guesses.</p></div>",
        unsafe_allow_html=True)
    try:
        ensure_db()
    except Exception as exc:
        st.error(f"Database could not be prepared: {exc}")
        st.stop()

    if "events" not in st.session_state:
        st.session_state.events = []
    controls = st.columns([4, 1, 1, 1.6])
    paths = sorted(SCENARIOS_DIR.glob("*.json"),
                   key=lambda p: (p.stem != "full_day_patrol", p.stem))
    labels = {path.stem.replace("_", " "): path for path in paths}
    chosen = controls[0].selectbox("Scenario", list(labels), key="scenario_pick")
    replay = controls[1].button("Replay", type="primary", width="stretch",
                                key="replay_btn")
    if controls[2].button("Reset", width="stretch", key="reset_btn"):
        st.session_state.events = []
        st.session_state.decisions = []
        if "custom_result" in st.session_state:
            del st.session_state["custom_result"]
    if st.session_state.get("last_scenario") not in (None, chosen):
        st.session_state.decisions = []  # decisions belong to one scenario
    st.session_state.last_scenario = chosen
    kpi_slot = st.empty()
    status_slot = st.empty()
    map_slot = st.empty()
    if replay:
        try:
            do_replay(labels[chosen], status_slot, kpi_slot, map_slot)
        except Exception as exc:
            st.error(f"Replay failed: {exc}")
    try:
        alerts = evaluate(st.session_state.events)
    except Exception as exc:
        st.error(f"The rules could not run: {exc}")
        alerts = []
    render_kpis(kpi_slot, st.session_state.events, alerts)
    map_slot.markdown(map_html(st.session_state.events, alerts),
                      unsafe_allow_html=True)
    with controls[3]:
        day = min((e.ts_start[:10] for e in st.session_state.events), default="")
        st.download_button(
            "Download report", width="stretch", key="report_btn",
            data=incident_report(st.session_state.events, alerts,
                                 st.session_state.get("decisions", [])),
            file_name=report_filename(day), mime="text/markdown",
            disabled=not st.session_state.events)

    tabs = st.tabs(["Live Monitor", "Timeline", "Action Queue", "Frame Search",
                    "Memory vs Single-frame", "Ask the Agent", "About"])
    with tabs[0]:
        render_live(st.session_state.events, alerts)
    with tabs[1]:
        render_timeline(st.session_state.events)
    with tabs[2]:
        render_queue(alerts)
    with tabs[3]:
        render_search()
    with tabs[4]:
        render_comparison()
    with tabs[5]:
        render_ask()
    with tabs[6]:
        render_about()


if __name__ == "__main__":
    main()
