"""Action queue: recommended drone tasks by priority with an operator decision log.

Operators Confirm or Dismiss each task; the first decision wins and every
decision is kept in the log for the incident report.
"""
from __future__ import annotations

from dataclasses import dataclass

from drone_agent.alerts import SEVERITY_ORDER, Alert, rule_title

# Only actionable severities become tasks; info logs are records, not orders.
TASK_SEVERITIES = ("critical", "warning", "review")


@dataclass(frozen=True)
class Task:
    id: str
    priority: int  # severity rank, lower = sooner
    severity: str
    rule: str
    zone: str
    ts: str
    reason: str
    action: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    task_id: str
    decision: str  # confirmed | dismissed
    at: str        # ISO timestamp of the operator's click
    summary: str   # human-readable task reference for the log


def task_id(alert: Alert) -> str:
    """Stable id: rule, zone, time and evidence frames identify one alert."""
    return f"{alert.rule}:{alert.zone}:{alert.ts}:{','.join(alert.evidence)}"


def build_tasks(alerts: list[Alert]) -> list[Task]:
    """Actionable tasks ordered by severity, then by time."""
    tasks = [
        Task(id=task_id(a), priority=SEVERITY_ORDER[a.severity], severity=a.severity,
             rule=a.rule, zone=a.zone, ts=a.ts, reason=a.reason, action=a.action,
             evidence=a.evidence)
        for a in alerts if a.severity in TASK_SEVERITIES
    ]
    return sorted(tasks, key=lambda t: (t.priority, t.ts, t.id))


def decide(log: list[Decision], task: Task, decision: str, now: str) -> list[Decision]:
    """Record the operator's decision; the first decision for a task wins."""
    if any(entry.task_id == task.id for entry in log):
        return log
    summary = (f"{task.severity} {rule_title(task.rule, task.action)} "
               f"at {task.zone} {task.ts[11:16]}")
    return [*log, Decision(task.id, decision, now, summary)]


def status(task_id_value: str, log: list[Decision]) -> str:
    """pending | confirmed | dismissed for one task."""
    for entry in log:
        if entry.task_id == task_id_value:
            return entry.decision
    return "pending"


def open_tasks(tasks: list[Task], log: list[Decision]) -> list[Task]:
    return [task for task in tasks if status(task.id, log) == "pending"]
