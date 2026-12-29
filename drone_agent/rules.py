"""Alert rules: pure functions; every alert carries severity, a plain-English
reason, evidence frame_ids, gaps, and a recommended drone action."""
from __future__ import annotations

from datetime import datetime

from drone_agent.alerts import (Alert, SEVERITY_ORDER, is_alert, is_restricted,
                                load_zone_hours)
from drone_agent.events import Event
from drone_agent.memory import CONTINUITY_S, Memory, build_memory

LOITER_S = 120  # sustained presence before a loiter claim
GAP_RECHECK_S = 120  # zone unobserved above this -> re-check
VISIT_GAP_S = 300  # absence above this counts as a new visit
MIN_CONFIDENCE = 0.50  # below this: human review, never an auto-alert


def _delta(first: Event, second: Event) -> float:
    return (datetime.fromisoformat(second.ts_start)
            - datetime.fromisoformat(first.ts_start)).total_seconds()


def _gaps(observations: list[Event]) -> list[float]:
    return [_delta(a, b) for a, b in zip(observations, observations[1:])]


def _alert(rule: str, severity: str, reason: str, events: list[Event], action: str) -> Alert:
    return Alert(rule, severity, reason, tuple(e.frame_id for e in events),
                 tuple(e.gap_before_s for e in events), action,
                 events[0].zone, events[0].ts_start, events[0].entity_id)


def _by_entity(events: list[Event]) -> dict[tuple[str, str], list[Event]]:
    """Entity observations grouped by id and day (IDs reset daily)."""
    grouped: dict[tuple[str, str], list[Event]] = {}
    for event in sorted(events, key=lambda e: e.ts_start):
        grouped.setdefault((event.entity_id, event.ts_start[:10]), []).append(event)
    return grouped


def _sessions(observations: list[Event], max_gap: int = VISIT_GAP_S) -> list[list[Event]]:
    """Split observations into sessions; a gap above max_gap means it left."""
    sessions: list[list[Event]] = []
    for event in sorted(observations, key=lambda e: e.ts_start):
        gap = _delta(sessions[-1][-1], event) if sessions else max_gap + 1
        if gap <= max_gap:
            sessions[-1].append(event)
        else:
            sessions.append([event])
    return sessions


def night_intrusion(events: list[Event], hours: dict[str, str]) -> list[Alert]:
    """Person in a restricted zone during restricted hours -> immediate alert;
    low-confidence frames go to the review rule instead, never auto-alert."""
    out: list[Alert] = []
    for event in events:
        window = hours.get(event.zone, "")
        if (event.label == "person" and window and event.confidence >= MIN_CONFIDENCE
                and is_restricted(event.ts_start, window)):
            out.append(_alert(
                "night_intrusion", "critical",
                f"Person seen in {event.zone} at {event.ts_start[11:16]}, inside restricted hours {window}.",
                [event], f"Fly to {event.zone} now and hold visual contact; do not lose sight of the person."))
    return out


def restricted_zone(events: list[Event], hours: dict[str, str]) -> list[Alert]:
    """Allowed-hours presence: >=2 consecutive observations (gap <=30 s) alert;
    a single observation is logged only."""
    out: list[Alert] = []
    runs: dict[str, list[Event]] = {}
    for event in events:
        window = hours.get(event.zone, "")
        if (event.label in ("person", "vehicle") and window
                and event.confidence >= MIN_CONFIDENCE
                and not is_restricted(event.ts_start, window)):
            runs.setdefault(event.entity_id, []).append(event)
    for observations in runs.values():
        run: list[Event] = []
        for event in observations:
            if run and _delta(run[-1], event) <= CONTINUITY_S:
                run.append(event)
            else:
                out.extend(_restricted_run(run))
                run = [event]
        out.extend(_restricted_run(run))
    return out


def _restricted_run(run: list[Event]) -> list[Alert]:
    if not run:
        return []
    label, zone = run[0].label, run[0].zone
    if len(run) == 1:
        return [_alert("restricted_zone", "info",
                       f"{label.title()} observed once in {zone} during allowed hours - logged only (an alert needs 2 consecutive observations).",
                       run, "No action; logged for the record.")]
    return [_alert("restricted_zone", "warning",
                   f"{label.title()} present in {zone} across {len(run)} consecutive observations during allowed hours.",
                   run, f"Keep the camera on {zone} to confirm the presence; do not look away yet.")]


def loiter(events: list[Event]) -> list[Alert]:
    """Presence >=120 s in one session: loiter only when every gap <=30 s;
    across a larger gap never claim continuous loitering - recommend a re-check
    instead. A gap >300 s means the entity left, starting a new session."""
    out: list[Alert] = []
    for observations in _by_entity(events).values():
        for session in _sessions(observations):
            gaps = _gaps(session)
            if sum(gaps) < LOITER_S:
                continue
            label, zone = session[0].label, session[0].zone
            if max(gaps) <= CONTINUITY_S:
                out.append(_alert(
                    "loiter", "warning",
                    f"{label.title()} has stayed in {zone} for {sum(gaps):.0f} s across {len(session)} observations.",
                    session, f"Circle {zone} at 20 m to confirm the loiter; hold visual contact."))
            else:
                out.append(_alert(
                    "loiter", "warning",
                    f"{label.title()} in {zone} spans {sum(gaps):.0f} s but the zone was unobserved for {max(gaps):.0f} s - continuous presence cannot be claimed.",
                    session, f"Re-check required: sweep {zone} again; presence was not observed continuously."))
    return out


def visits(events: list[Event]) -> list[Alert]:
    """Repeat entries log 'visit N' as info - never an automatic alert."""
    out: list[Alert] = []
    for observations in _by_entity(events).values():
        zone = observations[0].zone
        for visit_no, session in enumerate(_sessions(observations)[1:], start=2):
            subject = " ".join(filter(None, (session[0].attributes.get("colour"),
                                             session[0].attributes.get("model")))) or session[0].label
            out.append(_alert("visit", "info",
                              f"{subject} entered {zone} again - visit {visit_no} today.",
                              session, "Log only; continue the planned patrol."))
    return out


def observation_loss(events: list[Event], open_alerts: list[Alert],
                     rechecked: set[str]) -> list[Alert]:
    """Gap >120 s with an open alert -> re-check, never a confirmed continuation."""
    open_keys = {(a.entity_id, a.zone) for a in open_alerts if is_alert(a)}
    return [_alert("observation_loss", "warning",
                   f"{e.zone} went unobserved for {e.gap_before_s} s while an alert was open; this sighting does not confirm continuous presence.",
                   [e], f"Re-check required: return to {e.zone} for a confirmation pass before extending the alert.")
            for e in events
            if e.gap_before_s > GAP_RECHECK_S and (e.entity_id, e.zone) in open_keys
            and e.entity_id not in rechecked]


def low_confidence(events: list[Event]) -> list[Alert]:
    """Confidence <0.50 -> human review, no automatic alert."""
    return [_alert("low_confidence", "review",
                   f"Blurry detection (confidence {event.confidence:.2f}) of {event.label} in {event.zone} - too weak for an automatic alert.",
                   [event], f"Send a closer pass over {event.zone} to get a sharper look before acting.")
            for event in events if event.confidence < MIN_CONFIDENCE]


def matching_notes(memory: Memory) -> list[Alert]:
    """Report 'possibly the same' merges instead of merging silently."""
    by_frame = {event.frame_id: event for event in memory.events}
    out: list[Alert] = []
    for frame_a, frame_b in memory.possibly_same:
        a, b = by_frame[frame_a], by_frame[frame_b]
        out.append(_alert("matching", "info",
                          f"{frame_a} and {frame_b} are possibly the same {a.label} (an attribute is missing on one side) - reported, not merged silently.",
                          [a, b], "No drone action; review the match if entity counts look wrong."))
    return out


def _dedupe(alerts: list[Alert]) -> list[Alert]:
    seen: set[tuple[object, ...]] = set()
    out: list[Alert] = []
    for alert in alerts:
        key = (("recheck", alert.zone, alert.entity_id) if alert.action.startswith("Re-check")
               else (alert.rule, alert.severity, alert.zone, alert.entity_id, alert.evidence))
        if key not in seen:
            seen.add(key)
            out.append(alert)
    return out


def evaluate(events: list[Event], hours: dict[str, str] | None = None) -> list[Alert]:
    """Run every rule over the events; returns alerts, logs and review items,
    deduplicated and sorted by time (most severe first at a timestamp)."""
    zone_hours = hours if hours is not None else load_zone_hours()
    memory = build_memory(events)
    alerts = night_intrusion(memory.events, zone_hours)
    alerts += restricted_zone(memory.events, zone_hours)
    alerts += loiter(memory.events)
    alerts += visits(memory.events)
    alerts += low_confidence(memory.events)
    alerts += matching_notes(memory)
    rechecked = {a.entity_id for a in alerts if a.rule == "loiter" and a.action.startswith("Re-check")}
    alerts += observation_loss(memory.events, alerts, rechecked)
    return sorted(_dedupe(alerts), key=lambda a: (a.ts, SEVERITY_ORDER[a.severity]))
