"""Incident report: a downloadable Markdown summary of the indexed shift."""
from __future__ import annotations

from datetime import datetime

from drone_agent.alerts import Alert, is_alert
from drone_agent.ask import summarize
from drone_agent.coverage import day_coverage, human
from drone_agent.events import Event
from drone_agent.memory import CONTINUITY_S, zone_timeline
from drone_agent.queue import Decision

DISCLAIMER = (
    "Unobserved stretches below are gaps in observation. The drone did NOT see these "
    "periods; never read them as continuous presence - re-check instead.")


def report_filename(day: str) -> str:
    return f"incident_report_{day or 'empty'}.md"


def _alert_rows(alerts: list[Alert]) -> list[str]:
    rows = ["| severity | rule | time | zone | reason | evidence | gaps | action |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for alert in alerts:
        rows.append(
            f"| {alert.severity} | {alert.rule} | {alert.ts[:16].replace('T', ' ')} "
            f"| {alert.zone} | {alert.reason} | {', '.join(alert.evidence)} "
            f"| {', '.join(human(g) for g in alert.gaps)} | {alert.action} |")
    return rows


def _gap_lines(events: list[Event]) -> list[str]:
    lines: list[str] = []
    zones = sorted({e.zone for e in events})
    for zone in zones:
        for start, end, kind in zone_timeline(events, zone):
            if kind != "gap":
                continue
            seconds = int((datetime.fromisoformat(end)
                           - datetime.fromisoformat(start)).total_seconds())
            if seconds > CONTINUITY_S:
                lines.append(f"- {zone}: {start[11:16]} to {end[11:16]} - "
                             f"{human(seconds)} unobserved (re-check before relying on it)")
    return lines


def incident_report(events: list[Event], alerts: list[Alert],
                    decisions: list[Decision] = ()) -> str:
    """Markdown incident report: summary, alerts, gaps, decisions, disclaimer."""
    if not events:
        return ("# Drone incident report\n\nNo frames are indexed - replay a scenario "
                "or index a frame before downloading a report.\n")
    day = min(e.ts_start[:10] for e in events)
    loud = [a for a in alerts if is_alert(a)]
    review = [a for a in alerts if a.severity == "review"]
    lines = [
        "# Drone incident report",
        "",
        f"**Day:** {day}  ",
        f"**Frames:** {len({e.frame_id for e in events})}  ",
        f"**Observations:** {len(events)}  ",
        f"**Alerts:** {len(loud)}  **Needs review:** {len(review)}  "
        f"**Decisions:** {len(decisions)}",
        "",
        "## Summary",
        "",
    ]
    lines += [summarize(events, alerts), ""]
    lines += ["## Coverage", ""]
    for cov in day_coverage(events):
        lines.append(f"- {cov.zone.replace('_', ' ').title()}: observed {human(cov.observed_s)} "
                     f"({cov.percent}%), unobserved {human(cov.unobserved_s)}, {cov.frames} frame(s)")
    lines += ["", "## Alerts", ""]
    lines += _alert_rows(alerts) if alerts else ["No alerts were raised for this shift."]
    lines += ["", "## Unobserved stretches", ""]
    gaps = _gap_lines(events)
    lines += gaps or ["No zone went unobserved for more than 30 s."]
    lines += ["", "## Operator decisions", ""]
    if decisions:
        lines += ["| time | task | decision |", "| --- | --- | --- |"]
        lines += [f"| {d.at[11:19]} | {d.summary} | {d.decision} |" for d in decisions]
    else:
        lines.append("No tasks were confirmed or dismissed.")
    lines += ["", "## Note on observation gaps", "", DISCLAIMER, ""]
    return "\n".join(lines)
