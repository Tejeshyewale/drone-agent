"""About tab: architecture diagram, limitations, and scaling notes."""
from __future__ import annotations

import streamlit as st

ARCHITECTURE = """
```
frames (JSON scenario)        telemetry (zone, lat, lon, alt)
        |                                |
        +----------- ingest ------------+
                    |
                    v
        structured Event (validated)
                    |
                    v
        SQLite index  drone_agent.db        <- typed insert / query
                    |
                    v
        cross-frame memory: entity IDs, attribute matching,
        daily resets, gap tracking (no frame = unobserved)
                    |
                    v
        alert rules (pure functions, one per rule):
        night intrusion | restricted zone | loiter | visits |
        observation loss | low confidence | matching notes
                    |
                    +--> dashboard
                           |-- property map (drone position, zone status)
                           |-- coverage timeline (observed vs unobserved)
                           |-- action queue (confirm / dismiss + decision log)
                           |-- frame search, alert details, incident report
                           |-- memory vs single-frame comparison
                           `-- Ask the Agent (SQLite facts only, optional LLM)
```
"""

LIMITATIONS = """
- Scripted JSON scenarios stand in for video; real frames and a vision model come last,
  and they would produce the same Event schema.
- The map is a schematic, not a GPS geofence; zones come from config/zones.json.
- Entity matching is attribute-based: a conflicting colour or model splits entities,
  a missing one only yields "possibly the same" - reported, never merged silently.
- **Gaps mean the drone did not observe.** Nothing in this console claims presence
  across an unobserved stretch; it recommends a re-check instead.
- Ground truth for the comparison is authored per scenario in config/expected_alerts.json.
- The LLM path is optional and answers only from indexed facts; without a key the
  console labels answers as a rule-based fallback.
"""

SCALING = """
- Every event already carries `drone_id`: add drones by writing their frames into the
  same schema and filtering queries (store, map, timeline) on `drone_id`.
- Memory and rules are pure functions over lists of events, so they shard cleanly -
  run one worker per drone_id and merge alert streams by timestamp.
- The action queue is keyed by alert identity; in a fleet a coordinator would assign
  each confirmed task to the nearest free drone and keep one shared decision log.
- SQLite is plenty to roughly 10^5 events per day; beyond that partition by day and
  move the index to Postgres without changing the Event schema.
- Zone config and restricted hours stay global, so every drone enforces one policy.
"""


def render_about() -> None:
    st.markdown(
        """
**Mission** - a drone security analyst that turns frame + telemetry into a SQLite event
index, tracks what the drone observed across frames, and raises rule-based alerts.

**The differentiator** - the agent tracks what the drone did **NOT** observe. It never
claims continuous loitering across an unobserved gap; it recommends a re-check instead.

**Rules** - night intrusion (person in a restricted zone 22:00-05:00 -> immediate);
restricted zone (2 consecutive observations in allowed hours); loiter (>=120 s, gaps
<=30 s, otherwise re-check); visits (log only); observation loss (>120 s unobserved ->
re-check); low confidence (<0.50 -> human review, no auto-alert).
""")
    st.markdown("<div class='section-title'>Architecture</div>", unsafe_allow_html=True)
    st.markdown(ARCHITECTURE)
    st.markdown("<div class='section-title'>Limitations</div>", unsafe_allow_html=True)
    st.markdown(LIMITATIONS)
    st.markdown("<div class='section-title'>Scaling to many drones</div>",
                unsafe_allow_html=True)
    st.markdown(SCALING)
    st.caption("Stack: Python 3.11+, SQLite (stdlib), Streamlit, pytest. "
               "No LangChain, no vector DB, no model training.")
