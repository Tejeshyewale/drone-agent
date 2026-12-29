"""Observed vs unobserved time per zone (coverage of the indexed day).

A frame covers its zone for the 30 s continuity window; anything beyond
that is unobserved time the drone must re-check.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from drone_agent.events import ZONES, Event
from drone_agent.memory import CONTINUITY_S

DAY_S = 86400


@dataclass(frozen=True)
class Coverage:
    zone: str
    frames: int
    observed_s: int
    unobserved_s: int

    @property
    def percent(self) -> float:
        return round(self.observed_s / DAY_S * 100, 2)


def _merge(windows: list[tuple[datetime, datetime]]) -> int:
    """Total seconds covered by overlapping [start, end] windows."""
    total = 0
    start: datetime | None = None
    end: datetime | None = None
    for win_start, win_end in sorted(windows):
        if start is None:
            start, end = win_start, win_end
        elif win_start <= end:
            end = max(end, win_end)
        else:
            total += int((end - start).total_seconds())
            start, end = win_start, win_end
    if start is not None and end is not None:
        total += int((end - start).total_seconds())
    return total


def zone_coverage(events: list[Event], zone: str, day: str) -> Coverage:
    """Coverage for one zone on one day; unobserved = the rest of the day."""
    day_start = datetime.fromisoformat(f"{day}T00:00:00")
    day_end = day_start + timedelta(days=1)
    windows: list[tuple[datetime, datetime]] = []
    for event in events:
        if event.zone != zone:
            continue
        start = max(datetime.fromisoformat(event.ts_start), day_start)
        end = min(start + timedelta(seconds=CONTINUITY_S), day_end)
        if start < day_end:
            windows.append((start, end))
    observed = _merge(windows)
    return Coverage(zone=zone, frames=len(windows), observed_s=observed,
                    unobserved_s=DAY_S - observed)


def day_coverage(events: list[Event]) -> list[Coverage]:
    """Coverage for every zone on the earliest indexed day."""
    if not events:
        return [Coverage(zone=zone, frames=0, observed_s=0, unobserved_s=DAY_S)
                for zone in ZONES]
    day = min(e.ts_start[:10] for e in events)
    return [zone_coverage(events, zone, day) for zone in ZONES]


def human(seconds: int) -> str:
    """'45 s', '3 min', '12 h 05 min' for reports and captions."""
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min"
    return f"{seconds // 3600} h {(seconds % 3600) // 60:02d} min"
