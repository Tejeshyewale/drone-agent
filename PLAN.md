# PLAN.md — Drone Security Analyst Agent

## Event schema (SQLite table `events`)
event_id PK, frame_id, ts_start, ts_end, drone_id, zone (main_gate|garage|driveway|perimeter),
entity_id, label (person|vehicle|unknown), activity, attributes (colour, model), description,
confidence 0-1, lat, lon, alt_m, observed (0/1), gap_before_s, source (rule|llm)

## Inputs and zones
Scripted JSON scenarios first (frame + telemetry); real video later, same event schema.
Zones (main_gate, garage, driveway, perimeter) with restricted hours in a config file; no GPS geofence.
Gap = no frame of that zone, even if telemetry continues.
Alert output: dashboard only. Priority if time runs short: cut polish and LLM extras before tests or deploy.

## Build steps
1. Schema + store — typed insert/query. **Done:** pytest round-trips one event; DB file created.
2. Ingest — JSON scenario -> validated event. **Done:** sample scenario yields one row, no NULLs.
3. Cross-frame memory — entity matching + gap tracking. **Done:** 60 s gap returns "re-check", never "continuous".
4. Alert rules — pure functions. **Done:** each rule passes at-threshold and below-threshold tests.
5. Streamlit dashboard — events, gaps, alerts. **Done:** runs on seeded scenario, all panels render.
6. Deploy to Streamlit Community Cloud, right after the dashboard. **Done:** public URL loads the scenario.
7. Follow-up questions + one-sentence summary. **Done:** delivered in chat.
8. Vision/LLM enrichment, last. **Done:** mocked test passes; no API key in repo.

## Alert rules and thresholds
- Night intrusion: person in a restricted zone 22:00-05:00 -> immediate alert.
- Restricted zone: person or vehicle in a restricted zone during allowed hours -> >=2 consecutive observations.
- Matching: same label, zone and compatible attributes; if unsure, report "possibly the same", never merge silently.
- Loiter: same entity for >=120 s of observed time; any gap >30 s inside the window -> "re-check required", not loiter.
- Vehicle visits: count zone entries per day; >=2 -> "entered twice today".
- Observation loss: gap >120 s while an alert is open -> re-check, not confirmed.
- Low confidence: confidence <0.50 -> human review, no auto-alert.

Every alert stores evidence frame_ids, gaps, and a recommended action.

## Open questions
1. Restricted hours: same 22:00-05:00 for every zone, or per-zone in the config?
2. Compatible attributes: must colour match, model match, or both?
3. Entity IDs: stable IDs in the scenario files, or assigned by the matcher?
4. Streamlit Community Cloud needs a public repo — ok for this prototype?
5. How should the 14 hours split between deploy polish and rules coverage?
