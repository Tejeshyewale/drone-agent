"""Ask the Agent: question answering over the SQLite event index only.

Pure functions so they can be tested without Streamlit. The LLM path is
optional and only used when the caller has a key; otherwise the caller
labels the answer as a rule-based fallback.
"""
from __future__ import annotations

import json
import urllib.request
from collections import Counter

from drone_agent.alerts import Alert, is_alert
from drone_agent.coverage import human
from drone_agent.events import Event

LLM_URL = "https://api.openai.com/v1/chat/completions"
LLM_MODEL = "gpt-4o-mini"
COUNTER_WORDS = ("object", "summary", "summarise", "summarize", "how many")
SYNONYMS = {"truck": "vehicle", "car": "vehicle", "van": "vehicle", "suv": "vehicle",
            "lorry": "vehicle", "man": "person", "woman": "person", "people": "person",
            "human": "person", "driver": "person", "visitor": "person"}


def _entities(events: list[Event]) -> dict[str, list[Event]]:
    grouped: dict[str, list[Event]] = {}
    for event in events:
        grouped.setdefault(event.entity_id, []).append(event)
    return grouped


def cite(frames: list[str], limit: int = 8) -> str:
    """' [frames: s3-f1, s3-f2]' so every answer can be traced to the index."""
    unique = list(dict.fromkeys(frames))
    shown = ", ".join(unique[:limit])
    more = f" +{len(unique) - limit} more" if len(unique) > limit else ""
    return f" [frames: {shown}{more}]"


def summarize(events: list[Event], alerts: list[Alert]) -> str:
    """One-sentence summary of everything currently in the database."""
    if not events:
        return "The database is empty — replay a scenario or index a frame first."
    counts = Counter(event.label for event in events)
    zones = sorted({event.zone for event in events})
    day = events[0].ts_start[:10]
    loud = sum(1 for a in alerts if is_alert(a))
    review = sum(1 for a in alerts if a.severity == "review")
    return (
        f"On {day} the drone indexed {len({e.frame_id for e in events})} frames holding "
        f"{len(events)} observations ({', '.join(f'{n} {label}' for label, n in counts.items())}) "
        f"in {', '.join(zones)}, raising {loud} alert(s) and {review} item(s) for human review."
        + cite([e.frame_id for e in events])
    )


def _matches(event: Event, word: str) -> bool:
    haystack = " ".join(filter(None, (
        event.label, event.description, event.activity, event.zone, event.entity_id,
        *event.attributes.values(),
    ))).lower()
    return word in haystack


def _label_events(question: str, events: list[Event]) -> tuple[str, list[Event]] | None:
    """Find the object word the question is about ('truck' -> vehicle events)."""
    words = [w for w in question.lower().replace("?", " ").split() if len(w) > 2]
    for word in words:
        lookups = {word, SYNONYMS.get(word, word)}
        hits = [e for e in events if any(_matches(e, lookup) for lookup in lookups)]
        if hits:
            return word, hits
    return None


def _describe(word: str, hits: list[Event]) -> str:
    grouped = _entities(hits)
    parts: list[str] = []
    for entity_id, observations in grouped.items():
        times = ", ".join(o.ts_start[11:16] for o in observations)
        detail = observations[0].attributes
        suffix = f" ({', '.join(f'{k} {v}' for k, v in detail.items())})" if detail else ""
        parts.append(f"{entity_id or word} in {observations[0].zone} at {times}{suffix}")
    return (f"{len(hits)} {word} observation(s): " + "; ".join(parts) + "."
            + cite([e.frame_id for e in hits]))


def _gap_events(events: list[Event]) -> str:
    gappy = [e for e in events if e.gap_before_s > 30]
    if not gappy:
        return "Every zone in the database was observed continuously — no unobserved stretches."
    parts = [f"{e.zone} at {e.ts_start[11:16]} ({human(e.gap_before_s)} unobserved)"
             for e in gappy]
    return ("Unobserved stretches: " + "; ".join(parts)
            + " - never assume presence across these; re-check instead."
            + cite([e.frame_id for e in gappy]))


def answer(question: str, events: list[Event], alerts: list[Alert]) -> str:
    """Rule-based answer drawn only from the indexed events and alerts."""
    if not events:
        return "The database is empty — replay a scenario first, then ask again."
    q = question.lower().strip()
    if any(word in q for word in ("gap", "miss", "unobserved", "not observe", "lost")):
        return _gap_events(events)
    if "alert" in q or "suspicious" in q or "happen" in q:
        if not alerts:
            return "No alerts are recorded for the indexed frames."
        top = [a for a in alerts if is_alert(a)] or alerts
        return ("Alerts: " + "; ".join(
            f"{a.severity} {a.rule.replace('_', ' ')} at {a.zone} {a.ts[11:16]}" for a in top)
            + "." + cite([frame for a in top for frame in a.evidence]))
    if any(word in q for word in ("zone", "where")):
        per_zone = Counter(e.zone for e in events)
        return ("Observations by zone: "
                + ", ".join(f"{zone}: {n}" for zone, n in per_zone.most_common()) + "."
                + cite([e.frame_id for e in events]))
    if any(word in q for word in ("when", "time", "clock")):
        times = sorted(e.ts_start for e in events)
        return (f"The indexed frames run from {times[0][11:16]} to {times[-1][11:16]} "
                f"on {times[0][:10]}." + cite([e.frame_id for e in events]))
    found = _label_events(q, events)
    if found and not any(word in q for word in COUNTER_WORDS):
        return _describe(*found)
    return summarize(events, alerts)


def db_facts(events: list[Event], alerts: list[Alert]) -> str:
    """Compact JSON of the database contents, for an LLM to answer from."""
    return json.dumps({
        "summary": summarize(events, alerts),
        "events": [{
            "frame": e.frame_id, "time": e.ts_start[11:16], "label": e.label,
            "zone": e.zone, "entity": e.entity_id, "activity": e.activity,
            "attributes": e.attributes, "confidence": e.confidence,
            "gap_before_s": e.gap_before_s,
        } for e in events],
        "alerts": [{
            "severity": a.severity, "rule": a.rule, "reason": a.reason,
            "zone": a.zone, "time": a.ts[11:16], "action": a.action,
        } for a in alerts],
    }, ensure_ascii=False)


def ask_llm(question: str, events: list[Event], alerts: list[Alert], key: str) -> str:
    """Answer with an LLM, grounded strictly in the database facts."""
    prompt = (
        "You are a drone security analyst. Answer only from the FACTS below, in one "
        "sentence. If the facts do not contain the answer, say so. Never claim the drone "
        "observed something continuously across an unobserved gap.\n\n"
        f"FACTS: {db_facts(events, alerts)}\n\nQUESTION: {question}"
    )
    body = json.dumps({
        "model": LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 200, "temperature": 0,
    }).encode("utf-8")
    request = urllib.request.Request(LLM_URL, data=body, headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload["choices"][0]["message"]["content"].strip()
