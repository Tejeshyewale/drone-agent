"""Cross-frame memory: entity matching, daily IDs, and gap tracking."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from drone_agent.events import Event

CONTINUITY_S = 30  # a gap above this breaks continuous presence (PLAN: >30 s)


def _ts(event: Event) -> datetime:
    return datetime.fromisoformat(event.ts_start)


def _verdict(a: dict[str, str], b: dict[str, str]) -> str:
    """'different' when a shared attribute conflicts, 'possibly' when one side
    is missing an attribute, 'exact' otherwise."""
    keys = set(a) | set(b)
    if any(a.get(key) and b.get(key) and a[key] != b[key] for key in keys):
        return "different"
    if any((key in a) != (key in b) for key in keys):
        return "possibly"
    return "exact"


@dataclass
class Memory:
    """Events with entity_id assigned (person-1, vehicle-1, reset daily)."""

    events: list[Event]
    entities: dict[str, list[Event]] = field(default_factory=dict)
    possibly_same: list[tuple[str, str]] = field(default_factory=list)  # frame pairs


def build_memory(events: list[Event]) -> Memory:
    """Match observations to entities by label, zone and compatible attributes.
    Different colour or model = different entity; a missing attribute merges
    with a report ('possibly the same'), never silently."""
    ordered = sorted(events, key=lambda e: (e.ts_start, e.frame_id))
    registry: dict[str, tuple[str, str, dict[str, str], str]] = {}
    counters: dict[tuple[str, str], int] = {}
    assigned: list[Event] = []
    possibly_same: list[tuple[str, str]] = []
    for event in ordered:
        date = event.ts_start[:10]
        match_id: str | None = None
        verdict = "exact"
        for eid, (label, zone, attrs, edate) in registry.items():
            if (label, zone, edate) != (event.label, event.zone, date):
                continue
            found = _verdict(attrs, event.attributes)
            if found == "exact":
                match_id, verdict = eid, "exact"
                break
            if found == "possibly" and match_id is None:
                match_id, verdict = eid, "possibly"
        if match_id is None:
            counters[(date, event.label)] = counters.get((date, event.label), 0) + 1
            match_id = f"{event.label}-{counters[(date, event.label)]}"
            registry[match_id] = (event.label, event.zone, dict(event.attributes), date)
        else:
            label, zone, attrs, edate = registry[match_id]
            if verdict == "possibly":
                previous = registry_events(match_id, assigned)
                possibly_same.append((previous, event.frame_id))
            registry[match_id] = (label, zone, {**attrs, **event.attributes}, edate)
        assigned.append(_with_entity(event, match_id))
    entities: dict[str, list[Event]] = {}
    for event in assigned:
        entities.setdefault(event.entity_id, []).append(event)
    return Memory(events=assigned, entities=entities, possibly_same=possibly_same)


def registry_events(entity_id: str, assigned: list[Event]) -> str:
    """Most recent frame already assigned to this entity."""
    for event in reversed(assigned):
        if event.entity_id == entity_id:
            return event.frame_id
    return ""


def _with_entity(event: Event, entity_id: str) -> Event:
    return Event(**{**event.__dict__, "entity_id": entity_id})


def zone_timeline(events: list[Event], zone: str) -> list[tuple[str, str, str]]:
    """(start, end, kind) segments for one zone; kind is 'observed' when frames
    are <=30 s apart, 'gap' when the zone went unobserved in between."""
    observed = sorted((e for e in events if e.zone == zone), key=_ts)
    segments: list[tuple[str, str, str]] = []
    for previous, current in zip(observed, observed[1:]):
        kind = "observed" if (_ts(current) - _ts(previous)).total_seconds() <= CONTINUITY_S else "gap"
        segments.append((previous.ts_start, current.ts_start, kind))
    return segments
