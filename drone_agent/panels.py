"""Timeline and Frame Search tabs."""
from __future__ import annotations

import html
from datetime import datetime, timedelta
from datetime import time as dtime

import streamlit as st

from drone_agent import store
from drone_agent.alerts import Alert, rule_title
from drone_agent.coverage import day_coverage, human
from drone_agent.events import ZONES, Event
from drone_agent.memory import CONTINUITY_S
from drone_agent.queue import Task, build_tasks, decide, status
from drone_agent.rules import load_zone_hours
from drone_agent.ui import DB_PATH, WIDE, empty_state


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


def _row_segments(zone_events: list[Event], first: datetime,
                  last: datetime) -> list[tuple[datetime, datetime, str]]:
    """Observed windows (frame + 30 s continuity) between first and last frame;
    everything else in that range is unobserved and gets shaded."""
    windows: list[tuple[datetime, datetime]] = []
    for event in zone_events:
        start = datetime.fromisoformat(event.ts_start)
        windows.append((start, min(start + timedelta(seconds=CONTINUITY_S), last)))
    segments: list[tuple[datetime, datetime, str]] = []
    cursor = first
    for start, end in sorted(windows):
        if start > cursor:
            segments.append((cursor, start, "gap"))
        if end > cursor:
            segments.append((max(start, cursor), end, "observed"))
            cursor = end
    if cursor < last:
        segments.append((cursor, last, "gap"))
    return segments


def render_timeline(events: list[Event]) -> None:
    """One row per zone, first to last frame: clear markers for observed
    frames, shading for every stretch the drone did not observe."""
    if not events:
        st.markdown(empty_state("Replay a scenario to draw the observation timeline."))
        return
    render_coverage(events)
    stamps = sorted(datetime.fromisoformat(e.ts_start) for e in events)
    first, last = stamps[0], stamps[-1]
    span = max((last - first).total_seconds(), 1.0)
    hours = load_zone_hours()
    st.markdown("<div class='section-title'>Observation timeline - first to last frame</div>",
                unsafe_allow_html=True)
    st.markdown("<div class='legend'>Solid = observed window (frame + 30 s) &nbsp; "
                "shaded = unobserved (re-check, never assume presence) &nbsp; "
                "marker = observed frame</div>", unsafe_allow_html=True)
    for zone in ZONES:
        zone_events = sorted((e for e in events if e.zone == zone),
                             key=lambda e: e.ts_start)
        title = zone.replace("_", " ").title()
        st.markdown(f"<div class='zone-title'>{title} &nbsp; {len(zone_events)} frame(s)</div>",
                    unsafe_allow_html=True)
        if not zone_events:
            st.markdown("<div class='timeline-bar'><div class='seg-gap' style='width:100%'>"
                        "</div></div><span class='gap-chip'>No frames in range - fully "
                        "unobserved</span>", unsafe_allow_html=True)
            st.caption(f"Restricted hours: {hours.get(zone, 'not configured')}")
            continue
        bars = "".join(
            f"<div class='seg-{kind}' "
            f"style='width:{(end - start).total_seconds() / span * 100:.4f}%' "
            f"title='{start:%H:%M} to {end:%H:%M} {kind}'></div>"
            for start, end, kind in _row_segments(zone_events, first, last))
        dots = "".join(
            f"<span class='dot' "
            f"style='left:{(datetime.fromisoformat(e.ts_start) - first).total_seconds() / span * 100:.4f}%' "
            f"title='{html.escape(e.frame_id)} {e.ts_start[11:16]}'></span>"
            for e in zone_events)
        middle = first + (last - first) / 2
        st.markdown(
            f"<div class='timeline-bar'>{bars}</div><div class='dots'>{dots}</div>"
            f"<div class='ticks'><span>{first:%H:%M}</span><span>{middle:%H:%M}</span>"
            f"<span>{last:%H:%M}</span></div>", unsafe_allow_html=True)
        for earlier, later in zip(zone_events, zone_events[1:]):
            seconds = int((datetime.fromisoformat(later.ts_start)
                           - datetime.fromisoformat(earlier.ts_start)).total_seconds())
            if seconds > CONTINUITY_S:
                st.markdown(
                    f"<span class='gap-chip'>{earlier.ts_start[11:16]} to "
                    f"{later.ts_start[11:16]} - {human(seconds)} unobserved - re-check, "
                    f"never assume presence</span>", unsafe_allow_html=True)
        st.caption(f"Restricted hours: {hours.get(zone, 'not configured')}")


def _task_card(task: Task, state: str) -> str:
    esc = html.escape
    return (
        f"<div class='alert-card sev-{task.severity}'>"
        f"<div class='alert-head'><span class='badge {task.severity}'>{task.severity.upper()}</span>"
        f"<span class='rule'>{esc(rule_title(task.rule, task.action))}</span>"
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
        "confidence": f"{e.confidence:.2f}", "gap": human(e.gap_before_s),
        "entity": e.entity_id,
    } for e in found]
    st.dataframe(rows, width="stretch", hide_index=True)
    st.caption(f"{len(rows)} frame(s) match.")
