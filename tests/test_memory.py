"""Tests for memory.py: entity IDs, attribute matching, gap tracking."""
from drone_agent.events import Event
from drone_agent.memory import build_memory, zone_timeline


def make_event(frame_id: str, ts: str, label: str = "person", zone: str = "garage",
               attributes: dict[str, str] | None = None, confidence: float = 0.9,
               gap: int = 0) -> Event:
    return Event(
        frame_id=frame_id, ts_start=ts, ts_end=ts, drone_id="drone-1",
        zone=zone, entity_id="", label=label, activity="unknown",
        attributes=attributes or {}, description=frame_id,
        confidence=confidence, lat=51.5, lon=-0.12, alt_m=30.0,
        observed=1, gap_before_s=gap, source="rule",
    )


def test_ids_are_person1_vehicle1_and_reset_daily() -> None:
    events = [
        make_event("f1", "2026-12-29T09:00:00"),
        make_event("f2", "2026-12-29T09:00:05", label="vehicle",
                   zone="driveway", attributes={"colour": "blue"}),
        make_event("f3", "2026-12-30T09:00:00"),  # next day
    ]
    ids = {e.frame_id: e.entity_id for e in build_memory(events).events}
    assert ids["f1"] == "person-1"
    assert ids["f2"] == "vehicle-1"
    assert ids["f3"] == "person-1"  # IDs reset daily


def test_different_colour_is_a_different_entity() -> None:
    events = [
        make_event("b1", "2026-12-29T09:00:00", label="vehicle",
                   zone="driveway", attributes={"colour": "blue"}),
        make_event("r1", "2026-12-29T09:05:00", label="vehicle",
                   zone="driveway", attributes={"colour": "red"}),
    ]
    assert [e.entity_id for e in build_memory(events).events] == ["vehicle-1", "vehicle-2"]


def test_different_zone_is_a_different_entity() -> None:
    events = [
        make_event("z1", "2026-12-29T09:00:00", zone="garage"),
        make_event("z2", "2026-12-29T09:30:00", zone="main_gate"),
    ]
    assert [e.entity_id for e in build_memory(events).events] == ["person-1", "person-2"]


def test_missing_attribute_is_possibly_the_same_and_reported() -> None:
    events = [
        make_event("m1", "2026-12-29T09:00:00", label="vehicle",
                   zone="driveway", attributes={"colour": "blue"}),
        make_event("m2", "2026-12-29T16:00:00", label="vehicle",
                   zone="driveway", attributes={}),
    ]
    memory = build_memory(events)
    assert [e.entity_id for e in memory.events] == ["vehicle-1", "vehicle-1"]
    assert memory.possibly_same == [("m1", "m2")]  # reported, never silent


def test_identical_attributes_stay_one_entity_without_notes() -> None:
    attrs = {"colour": "blue", "model": "ford f150"}
    events = [
        make_event("t1", "2026-12-29T09:15:00", label="vehicle",
                   zone="driveway", attributes=attrs),
        make_event("t2", "2026-12-29T16:40:00", label="vehicle",
                   zone="driveway", attributes=attrs),
    ]
    memory = build_memory(events)
    assert {e.entity_id for e in memory.events} == {"vehicle-1"}
    assert memory.possibly_same == []


def test_zone_timeline_marks_unobserved_gaps() -> None:
    events = [
        make_event("g1", "2026-12-29T14:00:00", gap=0),
        make_event("g2", "2026-12-29T14:03:00", gap=180),
    ]
    assert zone_timeline(events, "garage") == [
        ("2026-12-29T14:00:00", "2026-12-29T14:03:00", "gap"),
    ]
    close = [
        make_event("c1", "2026-12-29T14:00:00"),
        make_event("c2", "2026-12-29T14:00:30"),
    ]
    assert zone_timeline(close, "garage") == [
        ("2026-12-29T14:00:00", "2026-12-29T14:00:30", "observed"),
    ]
