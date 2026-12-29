# AGENTS.md

Stack: Python 3.11+, SQLite (stdlib `sqlite3`), Streamlit, pytest. No LangChain, no vector DB, no model training.
Flow: frame + telemetry -> structured event -> SQLite index -> memory across frames -> rule-based alerts -> dashboard. LLM and vision come last.
Differentiator: track what the drone did NOT observe. Never claim continuous loitering across an unobserved gap; recommend a re-check instead.

## Folder layout
drone_agent/
  events.py      # event dataclass + validation
  store.py       # SQLite schema, insert, query
  memory.py      # cross-frame memory, gap tracking
  rules.py       # alert rules (pure functions)
  app.py         # Streamlit dashboard
tests/           # test_*.py, one file per module

## Coding rules
- Small files (target <200 lines); typed functions, type hints everywhere.
- One alert rule per function; every rule has a pytest test, including the boundary at its threshold.
- No secrets in code; env vars only, nothing committed.
- Edit only what the task needs; no drive-by refactors or reformatting.
- Short replies; state what changed, where, and whether tests pass.
