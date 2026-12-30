"""Alert details: which rule fired, why, and the evidence frames behind it."""
from __future__ import annotations

from drone_agent.alerts import Alert
from drone_agent.coverage import human
from drone_agent.events import Event

RULE_WHY = {
    "night_intrusion": (
        "A person was seen in a restricted zone inside restricted hours "
        "(config/zones.json, default 22:00-05:00). One observation is enough, "
        "and confidence must be at least 0.50 or the frame goes to review instead."),
    "restricted_zone": (
        "Person or vehicle in a restricted zone during allowed hours: an alert needs "
        "at least 2 consecutive observations no more than 30 s apart; a single "
        "observation is logged only."),
    "loiter": (
        "The same entity was observed for at least 120 s: with every gap 30 s or less "
        "that is loitering; across a larger gap continuous presence cannot be claimed, "
        "so the rule reports a re-check instead."),
    "visit": (
        "The same entity entered the same zone again on the same day (an absence longer "
        "than 300 s splits visits). Visits are logged as 'visit N', never auto-alerted."),
    "observation_loss": (
        "A gap longer than 120 s while an alert was open: this sighting does not confirm "
        "continuous presence, so a confirmation pass is recommended first."),
    "low_confidence": (
        "Confidence below 0.50: too weak for an automatic alert, so the frame is "
        "handed to a human for review."),
    "matching": (
        "Two observations had conflicting or missing attributes: 'possibly the same' "
        "is reported instead of merging the entities silently."),
}


def _row(alert: Alert, event: Event) -> str:
    return (f"| {event.frame_id} | {event.ts_start[11:16]} | {event.label} "
            f"| {event.confidence:.2f} | {human(event.gap_before_s)} |")


def details_markdown(alert: Alert, events: list[Event]) -> str:
    """Evidence table, gaps, the rule that fired and why it fired."""
    by_frame: dict[str, list[Event]] = {}
    for event in events:
        if event.frame_id in alert.evidence and event.zone == alert.zone:
            by_frame.setdefault(event.frame_id, []).append(event)
    rows = [_row(alert, by_frame[frame][0]) for frame in alert.evidence if frame in by_frame]
    table = ("\n| frame | time | label | confidence | gap before |\n"
             "| --- | --- | --- | --- | --- |\n" + "\n".join(rows)) if rows else (
        "\nEvidence frames are not in the current index - replay the scenario to see them.")
    gaps = ", ".join(human(gap) for gap in alert.gaps) or "none recorded"
    why = RULE_WHY.get(alert.rule, "No rationale recorded for this rule.")
    return (
        f"**Rule that fired:** {alert.rule}\n\n"
        f"**Why:** {why}\n\n"
        f"**Reason:** {alert.reason}\n\n"
        f"**Gaps:** {gaps}\n\n"
        f"**Recommended action:** {alert.action}\n\n"
        f"**Evidence:**{table}\n"
    )
