"""Drone Security Analyst — Streamlit dashboard (dark security-operations UI).

Run with:  streamlit run streamlit_app.py
"""
from __future__ import annotations

import html
import time
from datetime import datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from typing import Any

import streamlit as st

from drone_agent import store
from drone_agent.alerts import Alert, is_alert
from drone_agent.events import (ZONES, Event, parse_activity, parse_attributes,
                                parse_label, parse_scenario, parse_zone, validate)
from drone_agent.memory import build_memory, zone_timeline
from drone_agent.rules import evaluate, load_zone_hours

ROOT = Path(__file__).resolve().parent
SCENARIOS_DIR = ROOT / "data" / "scenarios"
DB_PATH = ROOT / "drone_agent.db"
WIDE = ("1900-01-01T00:00:00", "2999-12-31T23:59:59")

CSS = """
.stApp { background-color: #0b0f14; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #0f141b; }
h1, h2, h3, h4 { color: #e6edf3 !important; font-family: "Segoe UI", system-ui, sans-serif; }
.hero p { color: #8b98a9; margin-top: 0; }
.kpi-card { background: linear-gradient(160deg, #141b25, #0f151d); border: 1px solid #222c3a;
  border-radius: 14px; padding: 14px 18px; margin-bottom: 10px; }
.kpi-value { font-size: 32px; font-weight: 700; color: #e6edf3; line-height: 1.1; }
.kpi-label { font-size: 11px; letter-spacing: 1.5px; text-transform: uppercase; color: #7d8b9c;
  margin-top: 4px; }
.alert-card { background: #111823; border: 1px solid #1e2733; border-left: 5px solid #26a69a;
  border-radius: 12px; padding: 12px 16px; margin: 10px 0; }
.alert-card.sev-critical { border-left-color: #ff4d4f; background: #191216; }
.alert-card.sev-warning { border-left-color: #faad14; background: #191610; }
.alert-card.sev-review { border-left-color: #4096ff; background: #10161f; }
.alert-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 6px; }
.badge { font-size: 10px; font-weight: 700; letter-spacing: 1px; padding: 2px 8px;
  border-radius: 999px; color: #0b0f14; background: #26a69a; }
.badge.critical { background: #ff4d4f; }
.badge.warning { background: #faad14; }
.badge.review { background: #4096ff; color: #eaf3ff; }
.rule { color: #aebdcd; font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }
.meta { color: #7d8b9c; font-size: 12px; }
.reason { color: #d7e0ea; font-size: 14px; margin: 4px 0; }
.action { color: #8ee6b8; font-size: 13px; margin-top: 6px; }
.evidence { color: #93a4b8; font-size: 12px; margin-top: 4px; }
.empty { border: 1px dashed #2a3442; border-radius: 12px; padding: 34px 20px; text-align: center;
  color: #7d8b9c; background: #0e131a; margin: 12px 0; }
.replay { background: #101826; border: 1px solid #1f2b3d; border-radius: 10px; padding: 10px 14px;
  color: #c9d4e0; font-size: 14px; margin-bottom: 8px; }
.section-title { color: #8b98a9; font-size: 12px; letter-spacing: 2px; text-transform: uppercase;
  margin: 18px 0 4px; }
.zone-title { color: #e6edf3; font-weight: 600; margin-top: 20px; }
.timeline-bar { display: flex; height: 26px; border-radius: 8px; overflow: hidden;
  border: 1px solid #222c3a; }
.seg-observed { background: #158f83; }
.seg-gap { background: repeating-linear-gradient(45deg, #3a2030 0 7px, #241420 7px 14px); }
.dots { position: relative; height: 14px; }
.dot { position: absolute; width: 8px; height: 8px; border-radius: 50%; background: #e6edf3;
  border: 2px solid #0b0f14; transform: translateX(-50%); top: 3px; }
.ticks { display: flex; justify-content: space-between; color: #66748a; font-size: 11px; }
.gap-chip { display: inline-block; background: #1a1218; border: 1px solid #3a2030; color: #e79aa8;
  border-radius: 999px; font-size: 12px; padding: 3px 10px; margin: 4px 6px 0 0; }
.legend { color: #7d8b9c; font-size: 12px; margin-top: 6px; }
"""


def inject_css() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def empty_state(message: str) -> str:
    return f"<div class='empty'>{html.escape(message)}</div>"


def alert_card(alert: Alert) -> str:
    """HTML card for one alert; every field is escaped before rendering."""
    esc = html.escape
    evidence = esc(", ".join(alert.evidence))
    gaps = esc(", ".join(f"{gap} s" for gap in alert.gaps))
    when = esc(alert.ts[:16].replace("T", " "))
    return (
        f"<div class='alert-card sev-{alert.severity}'>"
        f"<div class='alert-head'><span class='badge {alert.severity}'>{alert.severity.upper()}</span>"
        f"<span class='rule'>{esc(alert.rule.replace('_', ' '))}</span>"
        f"<span class='meta'>{when} · {esc(alert.zone)}</span></div>"
        f"<div class='reason'>{esc(alert.reason)}</div>"
        f"<div class='evidence'>Evidence: {evidence} · Gaps: {gaps}</div>"
        f"<div class='action'>▶ {esc(alert.action)}</div></div>"
    )


def render_kpis(slot: Any, events: list[Event], alerts: list[Alert]) -> None:
    cards = [
        ("Frames", len({e.frame_id for e in events})),
        ("Objects", len(events)),
        ("Alerts", sum(1 for a in alerts if is_alert(a))),
        ("Needs review", sum(1 for a in alerts if a.severity == "review")),
    ]
    with slot.container():
        for column, (label, value) in zip(st.columns(4), cards):
            column.markdown(
                f"<div class='kpi-card'><div class='kpi-value'>{value}</div>"
                f"<div class='kpi-label'>{label}</div></div>", unsafe_allow_html=True)


def group_frames(events: list[Event]) -> list[list[Event]]:
    frames: list[list[Event]] = []
    index_of: dict[str, int] = {}
    for event in events:
        if event.frame_id in index_of:
            frames[index_of[event.frame_id]].append(event)
        else:
            index_of[event.frame_id] = len(frames)
            frames.append([event])
    return frames


def do_replay(path: Path, status_slot: Any, kpi_slot: Any) -> None:
    """Process the scenario one frame at a time, updating the UI live."""
    frames = group_frames(parse_scenario(path))
    st.session_state.events = []
    total = len(frames)
    for number, frame in enumerate(frames, start=1):
        st.session_state.events = [*st.session_state.events, *frame]
        alerts = evaluate(st.session_state.events)
        current = {event.frame_id for event in frame}
        fresh = [a for a in alerts if current & set(a.evidence)]
        head = frame[0]
        with status_slot.container():
            st.markdown(
                f"<div class='replay'>▶ Frame {number}/{total} · <b>{html.escape(head.frame_id)}</b> · "
                f"{head.ts_start[11:16]} · zone <b>{html.escape(head.zone)}</b> · "
                f"{len(alerts)} alert(s) so far</div>", unsafe_allow_html=True)
            for alert in fresh[:3]:
                st.markdown(alert_card(alert), unsafe_allow_html=True)
        render_kpis(kpi_slot, st.session_state.events, alerts)
        time.sleep(0.7)
    with status_slot.container():
        st.success(f"Replay complete — {total} frames, {len(st.session_state.events)} objects indexed.")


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
            f"<div class='replay'>Parsed → <b>{esc(event.label)}</b> · {esc(event.zone)} · "
            f"{esc(event.activity)} · {esc(str(event.attributes) if event.attributes else 'no attributes')} · "
            f"confidence {event.confidence:.2f} · gap {event.gap_before_s} s</div>",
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
    render_custom_frame()


def render_timeline(events: list[Event]) -> None:
    if not events:
        st.markdown(empty_state("Replay a scenario to draw the observation timeline."))
        return
    day = min(e.ts_start[:10] for e in events)
    day_start = datetime.fromisoformat(f"{day}T00:00:00")
    day_end = day_start + timedelta(days=1)
    hours = load_zone_hours()
    total = 86400.0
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
            f"<div class='seg-{kind}' style='width:{(end - start).total_seconds() / total * 100:.4f}%' "
            f"title='{start:%H:%M} → {end:%H:%M} {kind}'></div>"
            for start, end, kind in segments)
        dots = "".join(
            f"<span class='dot' style='left:{(datetime.fromisoformat(e.ts_start) - day_start).total_seconds() / total * 100:.4f}%' "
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
                    f"<span class='gap-chip'>⚠ {start[11:16]} → {end[11:16]} · {seconds} s "
                    f"unobserved — re-check, never assume presence</span>", unsafe_allow_html=True)
        if not zone_events:
            st.markdown("<span class='gap-chip'>No frames at all — 100 % unobserved</span>",
                        unsafe_allow_html=True)
        st.caption(f"Restricted hours: {hours.get(zone, 'not configured')}")


def render_search() -> None:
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


def render_ask() -> None:
    st.markdown(empty_state("Ask the Agent arrives in Phase 3 — it will answer from the database only."))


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


def ensure_db() -> None:
    """Create and seed drone_agent.db on first start (idempotent)."""
    if DB_PATH.exists() and store.query_by_time(DB_PATH, *WIDE):
        return
    events: list[Event] = []
    for path in sorted(SCENARIOS_DIR.glob("*.json")):
        events += parse_scenario(path)
    store.init_db(DB_PATH)
    store.insert_events(DB_PATH, build_memory(events).events)


def main() -> None:
    st.set_page_config(page_title="Drone Security Analyst", page_icon="🛰️", layout="wide")
    inject_css()
    st.markdown(
        "<div class='hero'><h1>🛰️ Drone Security Analyst</h1>"
        "<p>Rule-based monitoring that reports gaps in observation, not guesses.</p></div>",
        unsafe_allow_html=True)
    try:
        ensure_db()
    except Exception as exc:
        st.error(f"Database could not be prepared: {exc}")
        st.stop()

    if "events" not in st.session_state:
        st.session_state.events = []
    kpi_slot = st.empty()
    controls = st.columns([4, 1, 1])
    paths = sorted(SCENARIOS_DIR.glob("*.json"))
    labels = {path.stem.replace("_", " "): path for path in paths}
    chosen = controls[0].selectbox("Scenario", list(labels), key="scenario_pick")
    replay = controls[1].button("▶ Replay", type="primary", width="stretch",
                                key="replay_btn")
    if controls[2].button("Reset", width="stretch", key="reset_btn"):
        st.session_state.events = []
        if "custom_result" in st.session_state:
            del st.session_state["custom_result"]
    status_slot = st.empty()
    if replay:
        try:
            do_replay(labels[chosen], status_slot, kpi_slot)
        except Exception as exc:
            st.error(f"Replay failed: {exc}")
    try:
        alerts = evaluate(st.session_state.events)
    except Exception as exc:
        st.error(f"The rules could not run: {exc}")
        alerts = []
    render_kpis(kpi_slot, st.session_state.events, alerts)

    tabs = st.tabs(["🎯 Live Monitor", "🕒 Timeline", "🔎 Frame Search",
                    "🧠 Ask the Agent", "ℹ️ About"])
    with tabs[0]:
        render_live(st.session_state.events, alerts)
    with tabs[1]:
        render_timeline(st.session_state.events)
    with tabs[2]:
        render_search()
    with tabs[3]:
        render_ask()
    with tabs[4]:
        render_about()


if __name__ == "__main__":
    main()
