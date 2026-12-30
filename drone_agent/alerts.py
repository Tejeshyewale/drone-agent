"""The Alert record and zone-hours configuration."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "zones.json"
ALERT_SEVERITIES = ("critical", "warning")
SEVERITY_ORDER = {"critical": 0, "warning": 1, "review": 2, "info": 3}


@dataclass(frozen=True)
class Alert:
    rule: str
    severity: str  # critical | warning | review | info
    reason: str  # plain English
    evidence: tuple[str, ...]  # frame_ids
    gaps: tuple[int, ...]  # gap_before_s of each evidence frame
    action: str  # recommended drone action
    zone: str
    ts: str
    entity_id: str = ""


def is_alert(alert: Alert) -> bool:
    """True for automatic alerts (critical/warning), False for logs and review items."""
    return alert.severity in ALERT_SEVERITIES


def rule_title(rule: str, action: str) -> str:
    """Display title: an unobserved-gap loiter is a re-check, never a loiter."""
    if rule == "loiter" and action.startswith("Re-check"):
        return "re-check required"
    return rule.replace("_", " ")


def alert_title(alert: Alert) -> str:
    return rule_title(alert.rule, alert.action)


def load_zone_hours(path: Path | None = None) -> dict[str, str]:
    """Zone -> restricted-hours window, from config/zones.json."""
    data = json.loads((path or DEFAULT_CONFIG).read_text(encoding="utf-8"))
    return {zone: info["restricted_hours"] for zone, info in data["zones"].items()}


def is_restricted(ts: str, hours: str) -> bool:
    """True inside a possibly midnight-crossing window like '22:00-05:00'."""
    start_s, end_s = hours.split("-")
    start = int(start_s[:2]) * 60 + int(start_s[3:])
    end = int(end_s[:2]) * 60 + int(end_s[3:])
    moment = datetime.fromisoformat(ts)
    now = moment.hour * 60 + moment.minute
    if start > end:  # window crosses midnight, e.g. 22:00-05:00
        return now >= start or now < end
    return start <= now < end
