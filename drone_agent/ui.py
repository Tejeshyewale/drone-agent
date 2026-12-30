"""Shared dashboard chrome: dark CSS, alert cards, KPI cards, frame grouping."""
from __future__ import annotations

import html
from pathlib import Path
from typing import Any

import streamlit as st

from drone_agent.alerts import Alert, alert_title, is_alert
from drone_agent.coverage import human
from drone_agent.events import Event

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS_DIR = ROOT / "data" / "scenarios"
DB_PATH = ROOT / "drone_agent.db"
WIDE = ("1900-01-01T00:00:00", "2999-12-31T23:59:59")

CSS = """
.stApp { background-color: #0b0f14; }
.block-container { padding-top: 1.1rem; padding-bottom: 1.2rem; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #0f141b; }
h1, h2, h3, h4 { color: #e6edf3 !important; font-family: "Segoe UI", system-ui, sans-serif; }
.hero { margin-bottom: 0.3rem; }
.hero h1 { margin-bottom: 0; font-size: 26px; line-height: 1.2; }
.hero p { color: #8b98a9; margin-top: 0; font-size: 13px; }
[data-testid="stTabs"] [role="tab"] { font-size: 13px; padding: 6px 14px; color: #8b98a9; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
  color: #8ee6b8; font-weight: 600;
  border-bottom: 2px solid #26a69a; background: #101826; }
[data-testid="stTextInput"] input, [data-testid="stTimeInput"] input,
[data-testid="stTextArea"] textarea, [data-baseweb="select"] > div {
  background-color: #141b25; color: #e6edf3; border-color: #2a3442; }
[data-testid="stWidgetLabel"] p, label { color: #c9d4e0 !important; }
[data-testid="stExpander"] summary { color: #c9d4e0; }
.kpi-card { background: linear-gradient(160deg, #141b25, #0f151d); border: 1px solid #222c3a;
  border-radius: 14px; padding: 12px 16px; margin-bottom: 10px; }
.kpi-value { font-size: 30px; font-weight: 700; color: #e6edf3; line-height: 1.1; }
.kpi-label { font-size: 11px; letter-spacing: 1.5px; text-transform: uppercase; color: #7d8b9c;
  margin-top: 4px; }
.alert-card { background: #111823; border: 1px solid #1e2733; border-left: 5px solid #26a69a;
  border-radius: 12px; padding: 12px 16px; margin: 8px 0 4px; }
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
.empty { border: 1px dashed #2a3442; border-radius: 12px; padding: 26px 20px; text-align: center;
  color: #7d8b9c; background: #0e131a; margin: 8px 0; }
.replay { background: #101826; border: 1px solid #1f2b3d; border-radius: 10px; padding: 10px 14px;
  color: #c9d4e0; font-size: 14px; margin-bottom: 8px; }
.section-title { color: #8b98a9; font-size: 12px; letter-spacing: 2px; text-transform: uppercase;
  margin: 14px 0 4px; }
.zone-title { color: #e6edf3; font-weight: 600; margin-top: 16px; }
.timeline-bar { display: flex; height: 26px; border-radius: 8px; overflow: hidden;
  border: 1px solid #222c3a; }
.seg-observed { background: #158f83; }
.seg-gap { background: repeating-linear-gradient(45deg, #3a2030 0 7px, #241420 7px 14px); }
.dots { position: relative; height: 16px; }
.dot { position: absolute; width: 11px; height: 11px; border-radius: 50%; background: #8ee6b8;
  border: 2px solid #0b0f14; box-shadow: 0 0 0 1px #26a69a; transform: translateX(-50%); top: 2px; }
.ticks { display: flex; justify-content: space-between; color: #66748a; font-size: 11px; }
.gap-chip { display: inline-block; background: #1a1218; border: 1px solid #3a2030; color: #e79aa8;
  border-radius: 999px; font-size: 12px; padding: 3px 10px; margin: 4px 6px 0 0; }
.legend { color: #7d8b9c; font-size: 12px; margin-top: 6px; }
.map-svg { background: #0e131a; border: 1px solid #222c3a; border-radius: 14px; padding: 8px; }
table.detail th, table.detail td { color: #d7e0ea; padding: 4px 10px; border-bottom: 1px solid #1e2733; }
table.detail th { color: #7d8b9c; font-size: 11px; text-transform: uppercase; letter-spacing: 1px; }
"""


def inject_css() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def empty_state(message: str) -> str:
    return f"<div class='empty'>{html.escape(message)}</div>"


def alert_card(alert: Alert) -> str:
    """HTML card for one alert; every field is escaped before rendering."""
    esc = html.escape
    evidence = esc(", ".join(alert.evidence))
    gaps = esc(", ".join(human(gap) for gap in alert.gaps))
    when = esc(alert.ts[:16].replace("T", " "))
    return (
        f"<div class='alert-card sev-{alert.severity}'>"
        f"<div class='alert-head'><span class='badge {alert.severity}'>{alert.severity.upper()}</span>"
        f"<span class='rule'>{esc(alert_title(alert))}</span>"
        f"<span class='meta'>{when} · {esc(alert.zone)}</span></div>"
        f"<div class='reason'>{esc(alert.reason)}</div>"
        f"<div class='evidence'>Evidence: {evidence} · Gaps: {gaps}</div>"
        f"<div class='action'>Action: {esc(alert.action)}</div></div>"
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
