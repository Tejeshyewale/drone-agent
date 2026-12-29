"""Tests for queue.py: priority order, decisions, decision log."""
from drone_agent.alerts import Alert
from drone_agent.queue import Decision, build_tasks, decide, open_tasks, status, task_id


def alert(rule: str, severity: str, ts: str, zone: str = "garage",
          evidence: tuple[str, ...] = ("f1",)) -> Alert:
    return Alert(rule, severity, f"{rule} reason", evidence, (0,),
                 "Fly to the zone", zone, ts)


def test_info_logs_become_no_tasks_and_order_is_by_priority_then_time() -> None:
    tasks = build_tasks([
        alert("restricted_zone", "info", "2026-12-29T09:00:00"),
        alert("low_confidence", "review", "2026-12-29T23:47:00"),
        alert("loiter", "warning", "2026-12-29T14:00:00"),
        alert("night_intrusion", "critical", "2026-12-30T00:10:00"),
        alert("night_intrusion", "critical", "2026-12-29T00:01:00"),
    ])
    assert [t.severity for t in tasks] == ["critical", "critical", "warning", "review"]
    assert tasks[0].ts < tasks[1].ts  # same severity keeps time order


def test_task_id_is_stable_and_distinguishes_alerts() -> None:
    a = alert("loiter", "warning", "2026-12-29T14:00:00")
    b = alert("loiter", "warning", "2026-12-29T14:00:00", evidence=("f2",))
    assert task_id(a) == task_id(a)
    assert task_id(a) != task_id(b)


def test_first_decision_wins_and_log_grows() -> None:
    task = build_tasks([alert("night_intrusion", "critical", "2026-12-30T00:10:00")])[0]
    log = decide([], task, "confirmed", "2026-12-30T00:11:00")
    log = decide(log, task, "dismissed", "2026-12-30T00:12:00")  # ignored
    assert len(log) == 1
    assert log[0].decision == "confirmed"
    assert log[0].at == "2026-12-30T00:11:00"
    assert "critical night intrusion at garage" in log[0].summary
    assert status(task.id, log) == "confirmed"
    assert open_tasks([task], log) == []


def test_pending_tasks_stay_open_until_decided() -> None:
    tasks = build_tasks([
        alert("night_intrusion", "critical", "2026-12-30T00:10:00"),
        alert("loiter", "warning", "2026-12-29T14:00:00"),
    ])
    assert len(open_tasks(tasks, [])) == 2
    log = decide([], tasks[0], "dismissed", "2026-12-30T00:11:00")
    remaining = open_tasks(tasks, log)
    assert [t.severity for t in remaining] == ["warning"]
    assert status("unknown:task", log) == "pending"


def test_decision_log_keeps_every_task_reference() -> None:
    tasks = build_tasks([alert("loiter", "warning", "2026-12-29T14:00:00"),
                         alert("night_intrusion", "critical", "2026-12-30T00:10:00")])
    log: list[Decision] = []
    for index, task in enumerate(tasks):
        log = decide(log, task, "confirmed" if index == 0 else "dismissed",
                     f"2026-12-30T00:1{index}:00")
    assert len(log) == 2
    assert {entry.decision for entry in log} == {"confirmed", "dismissed"}
    assert all(entry.task_id in {t.id for t in tasks} for entry in log)
