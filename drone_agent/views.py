"""Live Monitor view: frame-by-frame replay, custom frame input, alert cards."""
from __future__ import annotations

import html
import time
from datetime import datetime
from datetime import time as dtime
from pathlib import Path
from typing import Any

import streamlit as st

from drone_agent import store
from drone_agent.alerts import Alert
from drone_agent.details import details_markdown
from drone_agent.events import (ZONES, Event, parse_activity, parse_attributes,
                                parse_label, parse_scenario, parse_zone, validate)
from drone_agent.coverage import human
from drone_agent.mapview import property_svg
from drone_agent.rules import evaluate
from drone_agent.ui import DB_PATH, WIDE, alert_card, empty_state, group_frames, render_kpis


def map_html(events: list[Event], alerts: list[Alert], now: str | None = None) -> str:
    """Property map markup for the current (or given) replay moment."""
    moment = now or max((e.ts_start for e in events),
                        default=datetime.now().isoformat(timespec="seconds"))
    return f"<div class='map-svg'>{property_svg(events, moment, alerts)}</div>"


def do_replay(path: Path, status_slot: Any, kpi_slot: Any, map_slot: Any) -> None:
    """Process the scenario one frame at a time, updating the UI live."""
    frames = group_frames(parse_scenario(path))
    st.session_state.events = []
    total = len(frames)
    for number, frame in enumerate(frames, start=1):
        st.session_state.events = [*st.session_state.events, *frame]
        alerts = evaluate(st.session_state.events)
        current = {event.frame_id for event in frame}
        fresh = sum(1 for a in alerts if current & set(a.evidence))
        head = frame[0]
        with status_slot.container():
            st.markdown(
                f"<div class='replay'>Frame {number}/{total} &nbsp; {html.escape(head.frame_id)} &nbsp; "
                f"{head.ts_start[11:16]} &nbsp; zone {html.escape(head.zone)} &nbsp; "
                f"{len(alerts)} alert(s) so far &nbsp; {fresh} new this frame</div>",
                unsafe_allow_html=True)
        map_slot.markdown(map_html(st.session_state.events, alerts, head.ts_start),
                          unsafe_allow_html=True)
        render_kpis(kpi_slot, st.session_state.events, alerts)
        time.sleep(0.7)
    with status_slot.container():
        st.caption(f"Replay complete - {total} frames, "
                   f"{len(st.session_state.events)} objects indexed.")


def analyze_custom(text: str, moment: dtime, confidence: float,
                   zone_choice: str) -> tuple[Event, list[Alert]]:
    """Parse a reviewer's typed frame and run the rules against the database."""
    if not text.strip():
        raise ValueError("the frame text is empty")
    db_events = store.query_by_time(DB_PATH, *WIDE)
    day = min((e.ts_start[:10] for e in db_events),
              default=datetime.now().date().isoformat())
    zone = parse_zone(text) if zone_choice.startswith("auto") else zone_choice
    if not zone:
        raise ValueError("no zone found in the text — pick one from the list")
    ts = f"{day}T{moment.strftime('%H:%M:%S')}"
    previous = [e for e in db_events if e.zone == zone and e.ts_start <= ts]
    gap = 0
    if previous:
        gap = int((datetime.fromisoformat(ts)
                   - datetime.fromisoformat(previous[-1].ts_start)).total_seconds())
    st.session_state.custom_n = st.session_state.get("custom_n", 0) + 1
    event = validate(Event(
        frame_id=f"custom-{st.session_state.custom_n}", ts_start=ts, ts_end=ts,
        drone_id="drone-1", zone=zone, entity_id="", label=parse_label(text),
        activity=parse_activity(text), attributes=parse_attributes(text),
        description=text, confidence=confidence, lat=51.5, lon=-0.12, alt_m=40.0,
        observed=1, gap_before_s=gap, source="rule",
    ))
    alerts = evaluate(db_events + [event])
    return event, [a for a in alerts if event.frame_id in a.evidence]


def render_custom_frame() -> None:
    st.markdown("<div class='section-title'>Custom frame</div>", unsafe_allow_html=True)
    st.caption("Type a frame and a time to see what the rules would do with it.")
    c1, c2, c3, c4 = st.columns([3, 1, 1, 2])
    text = c1.text_input("Frame text", placeholder="person near blue truck", key="custom_text")
    moment = c2.time_input("Time", value=dtime(23, 30), key="custom_time")
    confidence = c3.slider("Confidence", 0.0, 1.0, 0.9, 0.01, key="custom_conf")
    zone = c4.selectbox("Zone", ["auto (from text)"] + list(ZONES), key="custom_zone")
    if st.button("Analyze frame", key="analyze_btn"):
        try:
            st.session_state.custom_result = analyze_custom(text, moment, confidence, zone)
        except Exception as exc:  # never show a raw traceback
            if "custom_result" in st.session_state:
                del st.session_state["custom_result"]
            st.error(f"Could not analyze that frame: {exc}")
    if "custom_result" in st.session_state:
        event, found = st.session_state.custom_result
        esc = html.escape
        st.markdown(
            f"<div class='replay'>Parsed: <b>{esc(event.label)}</b> · {esc(event.zone)} · "
            f"{esc(event.activity)} · {esc(str(event.attributes) if event.attributes else 'no attributes')} · "
            f"confidence {event.confidence:.2f} · gap {human(event.gap_before_s)}</div>",
            unsafe_allow_html=True)
        if not found:
            st.markdown(empty_state("The rules have nothing to say about that frame."))
        for alert in found:
            st.markdown(alert_card(alert), unsafe_allow_html=True)


def render_live(events: list[Event], alerts: list[Alert]) -> None:
    if not events:
        st.markdown(empty_state("No frames yet — choose a scenario and press Replay to start monitoring."))
    elif not alerts:
        st.markdown(empty_state("All quiet — the rules raised nothing for these frames."))
    for severity, title in (("critical", "Critical"), ("warning", "Warning"),
                            ("review", "Needs review"), ("info", "Logs")):
        matching = [a for a in alerts if a.severity == severity]
        if not matching:
            continue
        st.markdown(f"<div class='section-title'>{title} · {len(matching)}</div>",
                    unsafe_allow_html=True)
        for alert in matching:
            st.markdown(alert_card(alert), unsafe_allow_html=True)
            with st.expander("Alert details"):
                st.markdown(details_markdown(alert, events))
    render_custom_frame()
