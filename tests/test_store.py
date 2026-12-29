"""Tests for store.py: schema, round-trip, and the three query functions."""
from dataclasses import replace
from pathlib import Path

import pytest

from drone_agent import store
from drone_agent.events import Event


def make_event(**overrides: object) -> Event:
    base: dict[str, object] = {
        "frame_id": "f001",
        "ts_start": "2026-12-29T00:01:00",
        "ts_end": "2026-12-29T00:01:00",
        "drone_id": "drone-1",
        "zone": "main_gate",
        "entity_id": "",
        "label": "person",
        "activity": "standing",
        "attributes": {"colour": "blue"},
        "description": "person standing at main_gate",
        "confidence": 0.91,
        "lat": 51.5074,
        "lon": -0.1278,
        "alt_m": 38.0,
        "observed": 1,
        "gap_before_s": 0,
        "source": "rule",
    }
    base.update(overrides)
    return Event(**base)  # type: ignore[arg-type]


def test_round_trip_one_event_creates_db(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    store.init_db(db)
    assert db.exists()

    original = make_event()
    event_id = store.insert_event(db, original)
    rows = store.query_by_label(db, "person")

    assert event_id == 1
    assert len(rows) == 1
    assert rows[0] == replace(original, event_id=event_id)


def test_row_has_no_nulls(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    store.insert_event(db, make_event())
    conn = store.connect(db)
    try:
        row = conn.execute("SELECT * FROM events").fetchone()
    finally:
        conn.close()
    assert row is not None
    assert all(value is not None for value in dict(row).values())


def test_query_by_time_range(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    store.insert_events(
        db,
        [
            make_event(frame_id="f-morning", ts_start="2026-12-29T09:15:00",
                       ts_end="2026-12-29T09:15:00"),
            make_event(frame_id="f-noon", ts_start="2026-12-29T12:30:00",
                       ts_end="2026-12-29T12:30:00"),
            make_event(frame_id="f-night", ts_start="2026-12-29T23:47:00",
                       ts_end="2026-12-29T23:47:00"),
        ],
    )
    rows = store.query_by_time(db, "2026-12-29T12:00:00", "2026-12-29T13:00:00")
    assert [row.frame_id for row in rows] == ["f-noon"]


def test_query_by_label(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    store.insert_events(
        db,
        [
            make_event(frame_id="f-person", label="person"),
            make_event(frame_id="f-truck", label="vehicle", zone="driveway"),
        ],
    )
    rows = store.query_by_label(db, "vehicle")
    assert [row.frame_id for row in rows] == ["f-truck"]


def test_query_by_zone(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    store.insert_events(
        db,
        [
            make_event(frame_id="f-gate", zone="main_gate"),
            make_event(frame_id="f-garage", zone="garage"),
        ],
    )
    rows = store.query_by_zone(db, "garage")
    assert [row.frame_id for row in rows] == ["f-garage"]


def test_query_rejects_unknown_label(tmp_path: Path) -> None:
    db = tmp_path / "events.db"
    store.init_db(db)
    with pytest.raises(ValueError):
        store.query_by_label(db, "drone")
