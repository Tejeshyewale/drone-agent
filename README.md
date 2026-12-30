# Drone Security Analyst

A rule-based drone security analyst: frame + telemetry → structured event → SQLite index →
cross-frame memory → rule-based alerts → Streamlit dashboard.

**Differentiator:** it tracks what the drone did **NOT** observe. It never claims continuous
loitering across an unobserved gap — it recommends a re-check instead.

## Run

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows: source .venv/bin/activate elsewhere
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The dashboard creates and seeds `drone_agent.db` from `data/scenarios/*.json` on first start.
Open the URL Streamlit prints (default http://localhost:8501), pick a scenario, press **▶ Replay**.

## Test

```bash
python -m pytest -q
```

## Layout

| Path | Purpose |
| --- | --- |
| `drone_agent/events.py` | Event dataclass, validation, frame-text parsing |
| `drone_agent/store.py` | SQLite schema, insert, query |
| `drone_agent/memory.py` | Entity IDs, attribute matching, gap tracking |
| `drone_agent/rules.py` | Alert rules (pure functions) |
| `drone_agent/alerts.py` | Alert record, zone-hours config |
| `drone_agent/ask.py` | "Ask the Agent" Q&A over the database only |
| `drone_agent/ui.py`, `views.py`, `panels.py` | Dashboard chrome, Live Monitor, Timeline/Search |
| `streamlit_app.py` | Entry point (tabs, replay controls) |
| `config/zones.json` | Restricted hours per zone (default 22:00–05:00) |
| `data/scenarios/` | Scripted JSON scenarios (same event schema as real video) |

## Alert rules

- **Night intrusion** — person in a restricted zone 22:00–05:00 → immediate critical alert.
- **Restricted zone** — ≥2 consecutive observations (gap ≤30 s) during allowed hours → warning; a single observation is logged only.
- **Loiter** — presence ≥120 s with every gap ≤30 s → warning; across a bigger gap it says "re-check required", never "loitering".
- **Visits** — repeat entries per entity/day are logged as "visit N" (info), never auto-alerted.
- **Observation loss** — a gap >120 s while an alert is open → re-check, never a confirmed continuation.
- **Low confidence** — confidence <0.50 → human review, no automatic alert.

Every alert carries a severity, a plain-English reason, evidence frame IDs, the gaps involved,
and a recommended drone action.

## Optional LLM answers

"Ask the Agent" answers from the SQLite index only. With no key it uses the rule-based
fallback and labels it as such. To enable LLM answers, put a key in `.streamlit/secrets.toml`
(git-ignored, never committed):

```toml
OPENAI_API_KEY = "sk-..." for ex only !!
```

## Stack

Python 3.11+, SQLite (stdlib), Streamlit, pytest. No LangChain, no vector DB, no model training.
