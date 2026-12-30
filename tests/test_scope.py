"""Selected-scenario scope: Ask, summary, timeline and report see one scenario."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from drone_agent.events import parse_scenario
from drone_agent.report import incident_report
from drone_agent.rules import evaluate

ROOT = Path(__file__).resolve().parents[1]
TRUCK = ROOT / "data" / "scenarios" / "truck_enters_twice.json"


def test_report_contains_only_the_selected_scenario() -> None:
    events = parse_scenario(TRUCK)
    text = incident_report(events, evaluate(events), [])
    assert "s3-f1" in text and "s3-f2" in text
    assert "s6-" not in text  # full-day frames never leak in


def test_ask_summary_and_timeline_use_only_the_selected_scenario() -> None:
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=120)
    at.run()
    assert not list(at.exception), list(at.exception)
    at.selectbox(key="scenario_pick").select("truck enters twice")
    at.run()
    assert not list(at.exception), list(at.exception)
    info = " ".join(item.value for item in at.info)
    assert "s3-f1" in info and "s6-" not in info  # summary is scenario-scoped

    example = [b for b in at.button
               if b.key == "example::What objects were in the video?"][0]
    example.click()
    at.run()
    assert not list(at.exception), list(at.exception)
    markdown = " ".join(item.value for item in at.markdown)
    assert "s3-f1" in markdown and "s6-" not in markdown  # answer + timeline markers


def test_timeline_markers_come_from_the_selected_scenario() -> None:
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=120)
    at.run()
    at.selectbox(key="scenario_pick").select("full day patrol")
    at.run()
    assert not list(at.exception), list(at.exception)
    markdown = " ".join(item.value for item in at.markdown)
    assert "s6-f1" in markdown  # full day shows its own 11 frames
