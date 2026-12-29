"""Tests for coverage.py: observed vs unobserved time per zone."""
from drone_agent.coverage import DAY_S, day_coverage, human, zone_coverage
from drone_agent.events import Event


def make_event(frame_id: str, ts: str, zone: str = "garage") -> Event:
    return Event(
        frame_id=frame_id, ts_start=ts, ts_end=ts, drone_id="drone-1",
        zone=zone, entity_id="", label="person", activity="unknown",
        attributes={}, description=frame_id, confidence=0.9,
        lat=51.5, lon=-0.12, alt_m=40.0, observed=1, gap_before_s=0, source="rule",
    )


def test_single_frame_covers_only_its_30s_window() -> None:
    cov = zone_coverage([make_event("f1", "2026-12-29T14:00:00")], "garage", "2026-12-29")
    assert cov.observed_s == 30
    assert cov.unobserved_s == DAY_S - 30
    assert cov.frames == 1
    assert cov.percent == 0.03


def test_overlapping_windows_merge() -> None:
    events = [make_event("f1", "2026-12-29T14:00:00"),
              make_event("f2", "2026-12-29T14:00:20")]  # 20 s apart -> one 50 s block
    cov = zone_coverage(events, "garage", "2026-12-29")
    assert cov.observed_s == 50
    far = [make_event("f1", "2026-12-29T14:00:00"),
           make_event("f2", "2026-12-29T14:10:00")]  # 10 min apart -> two windows
    assert zone_coverage(far, "garage", "2026-12-29").observed_s == 60


def test_zone_with_no_frames_is_fully_unobserved() -> None:
    cov = zone_coverage([make_event("f1", "2026-12-29T14:00:00")], "main_gate", "2026-12-29")
    assert cov.frames == 0 and cov.observed_s == 0 and cov.unobserved_s == DAY_S


def test_window_is_clipped_at_midnight() -> None:
    cov = zone_coverage([make_event("f1", "2026-12-29T23:59:50")], "garage", "2026-12-29")
    assert cov.observed_s == 10  # clipped at 00:00, not 30 s into tomorrow


def test_day_coverage_lists_every_zone_and_empty_input() -> None:
    cov = day_coverage([make_event("f1", "2026-12-29T14:00:00")])
    assert [c.zone for c in cov] == ["main_gate", "garage", "driveway", "perimeter"]
    assert sum(c.unobserved_s for c in cov) > 4 * DAY_S - 200
    empty = day_coverage([])
    assert all(c.unobserved_s == DAY_S and c.frames == 0 for c in empty)


def test_human_formats_seconds() -> None:
    assert human(45) == "45 s"
    assert human(180) == "3 min"
    assert human(3930) == "1 h 05 min"
