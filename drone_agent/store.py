"""SQLite schema, insert, and typed query functions."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from drone_agent.events import LABELS, ZONES, Event

SCHEMA: str = """
CREATE TABLE IF NOT EXISTS events (
    event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id     TEXT NOT NULL,
    ts_start     TEXT NOT NULL,
    ts_end       TEXT NOT NULL,
    drone_id     TEXT NOT NULL,
    zone         TEXT NOT NULL,
    entity_id    TEXT NOT NULL,
    label        TEXT NOT NULL,
    activity     TEXT NOT NULL,
    attributes   TEXT NOT NULL,
    description  TEXT NOT NULL,
    confidence   REAL NOT NULL,
    lat          REAL NOT NULL,
    lon          REAL NOT NULL,
    alt_m        REAL NOT NULL,
    observed     INTEGER NOT NULL,
    gap_before_s INTEGER NOT NULL,
    source       TEXT NOT NULL
)
"""

_INSERT_SQL: str = (
    "INSERT INTO events (frame_id, ts_start, ts_end, drone_id, zone, entity_id,"
    " label, activity, attributes, description, confidence, lat, lon, alt_m,"
    " observed, gap_before_s, source)"
    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
)


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path) -> Path:
    """Create the database file and schema if missing; return the path."""
    path = Path(db_path)
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
    return path


def _values(ev: Event) -> tuple[object, ...]:
    return (
        ev.frame_id, ev.ts_start, ev.ts_end, ev.drone_id, ev.zone, ev.entity_id,
        ev.label, ev.activity, json.dumps(ev.attributes, sort_keys=True),
        ev.description, ev.confidence, ev.lat, ev.lon, ev.alt_m,
        ev.observed, ev.gap_before_s, ev.source,
    )


def insert_event(db_path: str | Path, ev: Event) -> int:
    """Insert one event and return its event_id."""
    init_db(db_path)
    conn = connect(db_path)
    try:
        cursor = conn.execute(_INSERT_SQL, _values(ev))
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def insert_events(db_path: str | Path, events: list[Event]) -> list[int]:
    """Insert many events in one connection; return their event_ids."""
    init_db(db_path)
    conn = connect(db_path)
    try:
        ids = [int(conn.execute(_INSERT_SQL, _values(ev)).lastrowid) for ev in events]
        conn.commit()
        return ids
    finally:
        conn.close()


def _row_to_event(row: sqlite3.Row) -> Event:
    return Event(
        event_id=int(row["event_id"]),
        frame_id=row["frame_id"],
        ts_start=row["ts_start"],
        ts_end=row["ts_end"],
        drone_id=row["drone_id"],
        zone=row["zone"],
        entity_id=row["entity_id"],
        label=row["label"],
        activity=row["activity"],
        attributes=json.loads(row["attributes"]),
        description=row["description"],
        confidence=float(row["confidence"]),
        lat=float(row["lat"]),
        lon=float(row["lon"]),
        alt_m=float(row["alt_m"]),
        observed=int(row["observed"]),
        gap_before_s=int(row["gap_before_s"]),
        source=row["source"],
    )


def _query(
    db_path: str | Path,
    *,
    start: str | None = None,
    end: str | None = None,
    label: str | None = None,
    zone: str | None = None,
) -> list[Event]:
    init_db(db_path)
    clauses: list[str] = []
    params: list[object] = []
    if start is not None:
        clauses.append("ts_start >= ?")
        params.append(start)
    if end is not None:
        clauses.append("ts_start <= ?")
        params.append(end)
    if label is not None:
        if label not in LABELS:
            raise ValueError(f"unknown label: {label!r}")
        clauses.append("label = ?")
        params.append(label)
    if zone is not None:
        if zone not in ZONES:
            raise ValueError(f"unknown zone: {zone!r}")
        clauses.append("zone = ?")
        params.append(zone)
    sql = "SELECT * FROM events"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY ts_start, event_id"
    conn = connect(db_path)
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [_row_to_event(row) for row in rows]


def query_by_time(db_path: str | Path, start: str, end: str) -> list[Event]:
    """Events with ts_start inside [start, end] (ISO strings)."""
    return _query(db_path, start=start, end=end)


def query_by_label(db_path: str | Path, label: str) -> list[Event]:
    """Events with the given label (person | vehicle | unknown)."""
    return _query(db_path, label=label)


def query_by_zone(db_path: str | Path, zone: str) -> list[Event]:
    """Events observed in the given zone."""
    return _query(db_path, zone=zone)
