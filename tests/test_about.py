"""Tests for about.py: architecture, limitations and scaling sections."""
from drone_agent.about import ARCHITECTURE, LIMITATIONS, SCALING


def test_architecture_diagram_covers_the_whole_pipeline() -> None:
    for stage in ("telemetry", "ingest", "SQLite index", "cross-frame memory",
                  "alert rules", "property map", "action queue"):
        assert stage in ARCHITECTURE, stage
    assert ARCHITECTURE.count("|") > 10  # it is a drawn diagram, not prose


def test_limitations_state_the_gap_rule_honestly() -> None:
    assert "did not observe" in LIMITATIONS
    assert "re-check" in LIMITATIONS
    assert "config/expected_alerts.json" in LIMITATIONS   # ground truth is declared
    assert "scripted" in LIMITATIONS.lower()              # scenarios, not real video


def test_scaling_notes_explain_many_drones() -> None:
    assert "drone_id" in SCALING
    assert "shard" in SCALING
    assert "SQLite" in SCALING and "Postgres" in SCALING
    assert "coordinator" in SCALING
