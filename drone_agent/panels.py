"""Timeline and Frame Search tabs."""
from __future__ import annotations

import html
from datetime import datetime, timedelta
from datetime import time as dtime

import streamlit as st

from drone_agent import store
from drone_agent.alerts import Alert
from drone_agent.coverage import day_coverage, human
from drone_agent.events import ZONES, Event
from drone_agent.memory import zone_timeline
from drone_agent.queue import Task, build_tasks, decide, status
from drone_agent.rules import load_zone_hours
from drone_agent.ui import DB_PATH, WIDE, empty_state

TOTAL_S = 86400.0


def render_coverage(events: list[Event]) -> None:
    """Observed vs unobserved seconds for each zone on the indexed day."""
    st.markdown("<div class='section-title'>Coverage - observed vs unobserved</div>",
                unsafe_allow_html=True)
    for cov in day_coverage(events):
        title = cov.zone.replace("_", " ").title()
        st.markdown(
            f"<div class='zone-title'>{title}</div>"
            f"<div class='timeline-bar'>"
            f"<div class='seg-observed' style='width:{cov.percent}%'></div>"
            f"<div class='seg-gap' style='width:{100 - cov.percent}%'></div></div>"
            f"<div class='legend'>observed {human(cov.observed_s)} ({cov.percent}%) "
            f"&nbsp; unobserved {human(cov.unobserved_s)} &nbsp; {cov.frames} frame(s)</div>",
            unsafe_allow_html=True)


def render_timeline(events: list[Event]) -> None:
    """Per-zone observation bars; unobserved stretches are shaded and flagged."""
    if not events:
        st.markdown(empty_state("Replay a scenario to draw the observation timeline."))
        return
    render_coverage(events)
    day = min(e.ts_start[:10] for e in events)
    day_start = datetime.fromisoformat(f"{day}T00:00:00")
    day_end = day_start + timedelta(days=1)
    hours = load_zone_hours()
    st.markdown("<div class='legend'>▮ observed frames &nbsp; ▨ unobserved (re-check, never assume "
                "continuous presence)</div>", unsafe_allow_html=True)
    for zone in ZONES:
        st.markdown(f"<div class='zone-title'>{zone.replace('_', ' ').title()}</div>",
                    unsafe_allow_html=True)
        zone_events = [e for e in events if e.zone == zone]
        spans = zone_timeline(events, zone)
        observed = [(datetime.fromisoformat(s), datetime.fromisoformat(e))
                    for s, e, kind in spans if kind == "observed"]
        segments: list[tuple[datetime, datetime, str]] = []
        cursor = day_start
        for start, end in observed:
            if start > cursor:
                segments.append((cursor, start, "gap"))
            segments.append((start, end, "observed"))
            cursor = end
        if cursor < day_end:
            segments.append((cursor, day_end, "gap"))
        bars = "".join(
            f"<div class='seg-{kind}' style='width:{(end - start).total_seconds() / TOTAL_S * 100:.4f}%' "
            f"title='{start:%H:%M} to {end:%H:%M} {kind}'></div>"
            for start, end, kind in segments)
        dots = "".join(
            f"<span class='dot' style='left:{(datetime.fromisoformat(e.ts_start) - day_start).total_seconds() / TOTAL_S * 100:.4f}%' "
            f"title='{html.escape(e.frame_id)} {e.ts_start[11:16]}'></span>"
            for e in zone_events)
        st.markdown(
            f"<div class='timeline-bar'>{bars}</div><div class='dots'>{dots}</div>"
            f"<div class='ticks'><span>00:00</span><span>06:00</span><span>12:00</span>"
            f"<span>18:00</span><span>24:00</span></div>", unsafe_allow_html=True)
        for start, end, kind in spans:
            if kind == "gap":
                seconds = int((datetime.fromisoformat(end)
                               - datetime.fromisoformat(start)).total_seconds())
                st.markdown(
                    f"<span class='gap-chip'>{start[11:16]} to {end[11:16]} &nbsp; {seconds} s "
                    f"unobserved - re-check, never assume presence</span>", unsafe_allow_html=True)
        if not zone_events:
            st.markdown("<span class='gap-chip'>No frames at all — 100 % unobserved</span>",
                        unsafe_allow_html=True)
        st.caption(f"Restricted hours: {hours.get(zone, 'not configured')}")


def _task_card(task: Task, state: str) -> str:
    esc = html.escape
    return (
        f"<div class='alert-card sev-{task.severity}'>"
        f"<div class='alert-head'><span class='badge {task.severity}'>{task.severity.upper()}</span>"
        f"<span class='rule'>{esc(task.rule.replace('_', ' '))}</span>"
        f"<span class='meta'>{task.ts[:16].replace('T', ' ')} · {esc(task.zone)}</span>"
        f"<span class='badge'>{state.upper()}</span></div>"
        f"<div class='reason'>{esc(task.reason)}</div>"
        f"<div class='evidence'>Evidence: {esc(', '.join(task.evidence))}</div>"
        f"<div class='action'>Action: {esc(task.action)}</div></div>")


def render_queue(alerts: list[Alert]) -> None:
    """Recommended drone tasks by priority; Confirm/Dismiss with a decision log."""
    if "decisions" not in st.session_state:
        st.session_state.decisions = []
    log = st.session_state.decisions
    tasks = build_tasks(alerts)
    if not tasks:
        st.markdown(empty_state("No tasks - the rules have not asked for any drone action."))
    for task in tasks:
        state = status(task.id, log)
        card, confirm, dismiss = st.columns([7, 1, 1])
        card.markdown(_task_card(task, state), unsafe_allow_html=True)
        now = datetime.now().isoformat(timespec="seconds")
        if confirm.button("Confirm", key=f"confirm::{task.id}", width="stretch",
                          disabled=state != "pending"):
            st.session_state.decisions = decide(log, task, "confirmed", now)
        if dismiss.button("Dismiss", key=f"dismiss::{task.id}", width="stretch",
                          disabled=state != "pending"):
            st.session_state.decisions = decide(log, task, "dismissed", now)
    st.markdown("<div class='section-title'>Decision log</div>", unsafe_allow_html=True)
    if not log:
        st.caption("No decisions yet - confirm or dismiss a task above.")
    else:
        rows = [{"time": entry.at[11:19], "task": entry.summary, "decision": entry.decision}
                for entry in log]
        st.dataframe(rows, width="stretch", hide_index=True)
        st.caption(f"{len(rows)} decision(s) recorded; the incident report includes them.")


def render_search() -> None:
    """Search the SQLite index by time window, object and zone."""
    all_events = store.query_by_time(DB_PATH, *WIDE)
    if not all_events:
        st.markdown(empty_state("The database is empty — replay a scenario first."))
        return
    day = min(e.ts_start[:10] for e in all_events)
    c1, c2, c3, c4 = st.columns([1, 1, 2, 2])
    start = c1.time_input("From", value=dtime(0, 0), key="search_from")
    end = c2.time_input("To", value=dtime(23, 59), key="search_to")
    label = c3.selectbox("Object", ["All", "person", "vehicle", "unknown"], key="search_label")
    zone = c4.selectbox("Zone", ["All", *ZONES], key="search_zone")
    found = store.query_by_time(
        DB_PATH, f"{day}T{start.strftime('%H:%M:%S')}", f"{day}T{end.strftime('%H:%M:%S')}")
    if label != "All":
        found = [e for e in found if e.label == label]
    if zone != "All":
        found = [e for e in found if e.zone == zone]
    if not found:
        st.markdown(empty_state("No frames match those filters."))
        return
    rows = [{
        "time": e.ts_start[11:16], "frame": e.frame_id, "zone": e.zone, "label": e.label,
        "activity": e.activity,
        "attributes": ", ".join(f"{k}={v}" for k, v in e.attributes.items()),
        "confidence": f"{e.confidence:.2f}", "gap_s": e.gap_before_s, "entity": e.entity_id,
    } for e in found]
    st.dataframe(rows, width="stretch", hide_index=True)
    st.caption(f"{len(rows)} frame(s) match.")
