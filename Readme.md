# Restaurant Operations Watchtower

An agentic ops-monitoring platform that continuously observes a simulated restaurant, reasons about
operational changes through six specialized watcher agents, correlates issues into incidents via a
Supervisor agent, and routes them through an Incident Manager to department-specific dashboards.

**Stack:** FastAPI (backend) · Streamlit (frontend, multi-page) · LangGraph + LangChain (agent
orchestration) · Groq (LLM)

```
                         World State (single source of truth)
                                        │
          ┌───────────┬───────────┬────┴────┬────────────┬────────────┐
      Inventory     Kitchen    Delivery   Customer      Sales      Staffing
      Watcher       Watcher    Watcher    Experience    Watcher    Watcher
                                           Watcher
          └───────────┴───────────┴────┬────┴────────────┴────────────┘
                                        │        (deterministic, threshold-based)
                                 Supervisor Agent
                          (LangGraph graph, Groq-backed correlation)
                                        │
                                Incident Manager
                         (dedup, routing, lifecycle — no reasoning)
                                        │
              ┌──────────┬───────────┬─┴──────────┬────────────┬───────────┐
           Manager     Kitchen   Inventory     Delivery     Customer     Marketing
          Dashboard   Dashboard  Dashboard    Dashboard      Support     & Sales      Staffing
                                                              Dashboard   Dashboard    Dashboard
```

## How it works

1. `backend/event_generator.py` simulates restaurant activity across all six domains — orders, prep
   times, deliveries, reviews, staffing, revenue — every few seconds. It occasionally drifts into one
   of five named operational scenarios (`kitchen_bottleneck`, `delivery_delay`, `customer_complaints`,
   `sales_dip`, `staffing_shortage`) for 7–12 ticks so the demo has something to show, then self-corrects
   back to normal. Scenarios don't repeat back-to-back, so you see variety across departments.
2. Every event mutates `backend/world_state.py`, the single source of truth — inventory, kitchen,
   deliveries, staff, reviews, revenue, orders.
3. `backend/watchers.py` — six watchers (Inventory, Kitchen, Delivery, Customer Experience, Sales,
   Staffing) each read a snapshot of the World State every tick and emit structured `Observation`s using
   deterministic threshold logic. No LLM calls here — this keeps metric computation reliable and
   explainable, matching the design principle that **the AI reasons, it doesn't compute**.
4. `backend/orchestrator.py` groups each tick's observations by watcher domain before correlating —
   Inventory + Kitchen are merged when both fire (the flagship cross-domain case: a supply shortage
   causing a kitchen bottleneck), other domains stay separate so unrelated issues aren't falsely
   correlated into one incident.
5. `backend/agents.py` — the `SupervisorAgent` runs a small LangGraph graph (`analyze → finalize`) that
   sends each group of observations to Groq and asks it to correlate them into a single root-caused
   `Incident`. If no `GROQ_API_KEY` is set, it falls back to deterministic rule-based correlation (one
   rule set per watcher combination) so the app still runs end-to-end without credentials.
6. The `IncidentManager` dedupes incidents of the same type within a 45s rolling window so the UI isn't
   spammed every tick, and exposes them via the API — filterable by department.
7. `frontend/app.py` is the Manager Dashboard: restaurant-wide metrics, all active incidents, and an
   incidents-by-department breakdown. `frontend/pages/` holds one dashboard per department, each polling
   only its own metrics and incidents (filtered server-side via `/incidents?department=...`).

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# add your GROQ_API_KEY to .env (get one free at https://console.groq.com)
```

## Run

Terminal 1 — backend (from the project root):
```bash
uvicorn backend.main:app --reload --port 8000
```
(You can also run `python main.py` from inside `backend/` directly.)

Terminal 2 — frontend:
```bash
streamlit run frontend/app.py
```

Then open http://localhost:8501. The simulation starts as soon as the backend boots — no setup needed.
Use the sidebar to switch between the Manager overview and each department's dashboard. Incidents will
start appearing within 1–2 minutes as the sandbox naturally drifts through different scenarios.

## Project layout

```
backend/
  world_state.py      World State engine (thread-safe, single source of truth)
                       Domains: inventory, kitchen, orders, revenue, deliveries, staff, reviews
  event_generator.py  Simulated restaurant activity across all 6 domains, with named drift scenarios
  watchers.py          6 watcher agents (deterministic, threshold-based):
                         Inventory · Kitchen · Delivery · Customer Experience · Sales · Staffing
  agents.py             Supervisor Agent (LangGraph + Groq, with rule-based fallback) + Incident Manager
  orchestrator.py     Background event loop: generate → watch → group → correlate → route
  main.py                FastAPI app / REST endpoints (world-state, observations, incidents)
frontend/
  common.py              Shared fetch/render helpers used by every page
  app.py                 Manager Dashboard (overview across all departments)
  pages/
    1_Kitchen.py
    2_Inventory.py
    3_Delivery.py
    4_Customer_Support.py
    5_Marketing_Sales.py
    6_Staffing.py
```

## Design notes worth mentioning to a technical reader

- **Watchers never call an LLM.** All anomaly detection is deterministic threshold/EMA logic. This
  keeps the "is something wrong" decision auditable and cheap, and reserves the LLM for what it's
  actually good at: correlating multiple signals into a root cause and explaining it in plain language.
- **Grouping before correlating** avoids a common agentic-systems failure mode — feeding the LLM
  everything and hoping it correlates correctly. Domains that plausibly share a root cause (Inventory +
  Kitchen) are merged before hitting the Supervisor; unrelated domains are kept as separate incidents.
- **Graceful degradation without credentials.** Every rule-based fallback path is written to produce a
  fully-formed, sensible `Incident` object — the system is demoable with zero API keys configured.

## Extending

- Add a 7th watcher: follow the pattern in `watchers.py`, register it in `orchestrator.py`'s
  `ALL_WATCHERS` list, and add a `_fallback_incident` branch in `agents.py`.
- Add a new department dashboard: copy an existing page in `frontend/pages/`, filter `/incidents` by
  the relevant `affected_departments` value.
- Swap the simulated sandbox for a real POS/inventory/kitchen system by replacing
  `event_generator.py` with real webhook/event ingestion — nothing downstream of the World State needs
  to change.
