"""Schematic property map: zones, drone position, zone status, last seen."""
from __future__ import annotations

from datetime import datetime

from drone_agent.alerts import Alert, is_alert
from drone_agent.events import Event, ZONES

WIDTH, HEIGHT = 720, 400
# Schematic layout: perimeter fence around the property, entrance at the bottom.
RECTS: dict[str, tuple[int, int, int, int]] = {
    "perimeter": (12, 12, 696, 376),
    "garage": (70, 60, 210, 130),
    "main_gate": (275, 300, 180, 70),
    "driveway": (450, 120, 210, 190),
}
COLOURS = {"alert": "#ff4d4f", "review": "#4096ff", "observed": "#26a69a",
           "unobserved": "#66748a", "never": "#3a2030"}
OBSERVED_WINDOW_S = 30  # matches the gap definition: no frame for 30 s = unobserved


def _at(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def last_seen(events: list[Event], zone: str, now: str) -> str:
    """'just now', '3 min ago', 'never observed' for one zone at time now."""
    stamps = [_at(e.ts_start) for e in events if e.zone == zone]
    if not stamps:
        return "never observed"
    minutes = int((_at(now) - max(stamps)).total_seconds() // 60)
    return "just now" if minutes <= 0 else f"{minutes} min ago"


def zone_state(events: list[Event], zone: str, now: str,
               alerts: list[Alert]) -> str:
    """alert > review > observed (frame within 30 s) > unobserved > never."""
    zone_alerts = [a for a in alerts if a.zone == zone]
    if any(is_alert(a) for a in zone_alerts):
        return "alert"
    if any(a.severity == "review" for a in zone_alerts):
        return "review"
    stamps = [_at(e.ts_start) for e in events if e.zone == zone]
    if not stamps:
        return "never"
    if (_at(now) - max(stamps)).total_seconds() <= OBSERVED_WINDOW_S:
        return "observed"
    return "unobserved"


def drone_position(events: list[Event], now: str) -> tuple[float, float] | None:
    """Latest telemetry at or before now, mapped into the schematic canvas."""
    seen = [e for e in events if _at(e.ts_start) <= _at(now)]
    if not seen:
        return None
    latest = max(seen, key=lambda e: e.ts_start)
    lats = [e.lat for e in events] or [latest.lat]
    lons = [e.lon for e in events] or [latest.lon]
    lat_span = max(lats) - min(lats) or 1.0
    lon_span = max(lons) - min(lons) or 1.0
    x = 60 + (latest.lon - min(lons)) / lon_span * (WIDTH - 140)
    y = 60 + (max(lats) - latest.lat) / lat_span * (HEIGHT - 140)
    return x, y


def property_svg(events: list[Event], now: str, alerts: list[Alert]) -> str:
    """SVG schematic with zone boxes, status colours and the drone marker."""
    parts = [
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" width="100%" '
        f'style="max-width:{WIDTH}px" xmlns="http://www.w3.org/2000/svg">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#0e131a" rx="12"/>',
        '<text x="24" y="34" fill="#7d8b9c" font-size="12" '
        'letter-spacing="2">PROPERTY SCHEMATIC</text>',
    ]
    for zone in ZONES:
        x, y, w, h = RECTS[zone]
        state = zone_state(events, zone, now, alerts)
        colour = COLOURS[state]
        dashed = ' stroke-dasharray="6 5"' if zone == "perimeter" else ""
        parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{colour}22" '
            f'stroke="{colour}" stroke-width="2"{dashed}/>')
        label = zone.replace("_", " ").upper()
        seen = last_seen(events, zone, now)
        parts.append(f'<text x="{x + 14}" y="{y + 26}" fill="#e6edf3" font-size="14" '
                     f'font-weight="600">{label}</text>')
        parts.append(f'<text x="{x + 14}" y="{y + 46}" fill="{colour}" font-size="12">'
                     f'{state.upper()}</text>')
        parts.append(f'<text x="{x + 14}" y="{y + 64}" fill="#7d8b9c" font-size="12">'
                     f'last seen {seen}</text>')
    position = drone_position(events, now)
    if position:
        x, y = position
        parts += [
            f'<circle cx="{x:.0f}" cy="{y:.0f}" r="13" fill="#26a69a33" '
            f'stroke="#26a69a" stroke-width="2"/>',
            f'<circle cx="{x:.0f}" cy="{y:.0f}" r="4" fill="#8ee6b8"/>',
            f'<text x="{x + 18:.0f}" y="{y + 5:.0f}" fill="#8ee6b8" font-size="12">'
            f'drone-1</text>',
        ]
    else:
        parts.append(f'<text x="{WIDTH // 2}" y="{HEIGHT // 2}" fill="#7d8b9c" '
                     f'font-size="14" text-anchor="middle">no telemetry yet</text>')
    parts.append("</svg>")
    return "".join(parts)
