# Watchtower

> **An Agentic Operational Intelligence Framework**

Watchtower is an extensible framework for building AI-native operational intelligence systems. It ingests events from arbitrary operational environments, constructs a shared **Operational World State**, enables specialized watcher agents to monitor that state, correlates observations into actionable incidents, and routes those incidents to the appropriate stakeholders.

The current repository includes a **restaurant implementation as a reference adapter**.

Watchtower treats every operational environment as a living world rather than a static set of dashboards. Instead of requiring humans to poll databases and inspect metrics manually, it continuously observes the environment, proactively surfaces operational intelligence before issues escalate, and routes each incident to the people who can act on it.

The framework is intentionally **domain-agnostic**. Warehouses, hospitals, manufacturing plants, retail stores, logistics networks, cloud infrastructure, and engineering teams can all be modeled with the same core engine — each as a self-contained adapter that plugs into the framework.

---

## Architecture

```
┌────────────────────────┐        ┌──────────────────────┐
│   Event Sources        │        │   Dashboards         │
│   simulator · REST API │        │   Executive          │
│   webhooks (Phase 2)   │        │   Department pages   │
└───────────┬────────────┘        └──────────▲───────────┘
            │ normalized Event               │ consume incidents
            ▼                                 │
┌────────────────────────┐        ┌──────────┴───────────┐
│   Operational World    │        │   Incident Manager   │
│   State (typed)        │───────▶│   dedup · lifecycle   │
└───────────┬────────────┘        │   routing · escalate  │
            │ snapshot            │   notifications       │
            ▼                     └──────────────────────┘
┌────────────────────────┐                 ▲
│   Watcher Agents       │   observations  │
│   (generic, spec-      │─────────────────┘
│    driven, no LLM)     │
└───────────┬────────────┘
            │ grouped observations
            ▼
┌────────────────────────┐
│   Supervisor Agent     │   ← the only reasoning layer
│   LLM + deterministic  │
│   fallback             │
└────────────────────────┘
```

---

## Core Concepts

### Operational World State

The single source of truth for an operational environment. The schema is deliberately industry-neutral — every domain is expressed in the same typed vocabulary:

| Concept | Purpose | Restaurant example |
|---|---|---|
| **Resource** | A countable asset with a stock level and optional capacity | Inventory items, delivery drivers |
| **Workflow** | A throughput unit with a queue, cycle time, and utilization | Kitchen line, order fulfillment |
| **Workforce** | People on duty vs. required for the current load | Staff on shift, workload |
| **Business Metrics** | Volume, revenue, order value, promotions | Orders, revenue rate |
| **Customer State** | Satisfaction, complaints, feedback | Reviews, refunds |

The World State is thread-safe and event-driven: every change enters through a normalized **Event**, and any component can read a deep-copied **snapshot**. Rolling metric history is maintained per tracked metric, which powers the predictive early-warning agent.

### Event

A normalized operational event — the only thing that enters the World State. Adapters translate raw inputs (a simulator tick, a REST payload, a future webhook) into `Event` objects; a handler registered for the event type mutates the state. Unknown event types are ignored.

### Observation

A deterministic signal from a watcher that a metric breached its threshold: *who* noticed, *what* crossed, *how far* past expected, *how confident* we are.

### Incident

A correlated, routed operational problem. Produced **only** by the Supervisor, it carries a type, severity, confidence, root cause, affected departments, and recommendations.

### Prediction

A leading-indicator early warning: a metric trending toward its threshold but not yet across it. These surface *before* a watcher fires, giving operators lead time.

### Department

A routing target. Adapters declare their departments; incidents carry `affected_departments`, and both the API (`?department=...`) and the dashboards filter on them.

---

## Event Pipeline

1. **Ingest** — events arrive from an adapter's simulator (`tick()`) or the REST ingestion endpoint (`POST /events`), each normalized into an `Event`.
2. **Apply** — a registered handler mutates the World State.
3. **Observe** — generic watchers evaluate every metric spec against a snapshot and emit `Observation`s when thresholds breach (gated by cooldown + severity escalation).
4. **Correlate** — observations are grouped (adapter-declared cross-domain groups merge, e.g. Kitchen + Inventory), then handed to the Supervisor.
5. **Reason** — the Supervisor correlates each group into a single `Incident`.
6. **Route** — the Incident Manager dedups, tracks lifecycle, escalates, and notifies.

---

## Watchers

Watchers are **generic and deterministic** — they never perform LLM reasoning. The framework ships a single watcher engine that evaluates **metric specs**, so an adapter declares *what* to watch while the engine owns *how* to watch:

- threshold comparison (direction-aware, baseline-relative where applicable)
- severity classification (low / medium / high)
- emission gating so a persistent anomaly doesn't spam the feed (cooldown window, re-fire on severity escalation)

A metric spec declares its capability (`Workflow`, `Resource`, `Workforce`, `Business`, `Customer`, `Quality`), the watcher label it appears under, its value and threshold getters, and its severity function. Capability watchers like *Resource Watcher*, *Workflow Watcher*, or *Workforce Watcher* are realized as spec groupings of this one engine — a new domain adds specs, not code.

---

## Supervisor Agent

The Supervisor is the **only reasoning layer** in the pipeline.

- **LLM path** (default when a Groq key is set): a small LangGraph (`analyze → finalize`) using `ChatGroq`. The system prompt is domain-neutral — the adapter's display name, departments, and capabilities are injected, so the same prompt serves any industry.
- **Deterministic fallback** (no key, or LLM parse failure): matches the adapter's incident templates by longest watcher-trigger set, with severity/confidence computed from the observations. The framework runs end-to-end without any LLM.

---

## Incident Manager

Deliberately **deterministic** — no reasoning. Responsibilities:

- **Deduplicate** — merges a new incident into an open incident of the same type within a window
- **Lifecycle** — `OPEN → ACKNOWLEDGED → RESOLVED` via the API
- **Escalation** — raises severity + confidence when a fresher correlation is worse, with an escalation notification
- **Routing** — incidents carry `affected_departments` for filtering and dashboards
- **Notifications** — a pluggable `Notifier` protocol; Phase 1 ships a console notifier, Phase 2 adds Slack

---

## Domain Adapters

An adapter is a self-contained package that teaches the framework a new industry. It implements the `DomainAdapter` contract:

```python
class DomainAdapter(ABC):
    name: str                      # registry key, e.g. "warehouse"
    display_name: str              # "Warehouse Operations"
    def initial_state(self) -> dict            # seed the typed World State sections
    @property
    def event_handlers(self) -> dict           # event type -> handler(state, event)
    def tick(self, world_state) -> list        # simulator events (or [] if ingestion-only)
    def clock(self) -> dict                    # {label, period, multiplier} for the UI
    @property
    def metric_specs(self) -> list             # what to watch (drives the watcher engine)
    @property
    def incident_templates(self) -> list       # deterministic fallback correlation data
    @property
    def departments(self) -> list              # routing targets
    @property
    def correlation_groups(self) -> list       # cross-domain observation merges
    def augment_snapshot(self, snapshot) -> dict  # optional derived UI views
```

### Creating a new adapter

1. **Create a package** `adapters/<your_domain>/`.
2. **Implement `DomainAdapter`** (see the contract above) and instantiate it at module scope.
3. **Seed the World State** in `initial_state()` using the typed generic concepts — resources, workflows, workforce, business metrics, customer state.
4. **Map your events** in `event_handlers`: functions that mutate those typed sections.
5. **Declare what to watch** in `metric_specs`: value getters, thresholds, severity functions, watcher labels.
6. **Supply incident templates** for the deterministic Supervisor fallback.
7. **Register it** in `adapters/__init__.py` under `ADAPTERS`.
8. **Select it** with `ACTIVE_ADAPTER=<your_domain>` in `.env`.

That is the entire integration surface — **zero changes to the core framework**.

### Reference adapter: Restaurant

`adapters/restaurant/` demonstrates the pattern end to end. It simulates orders, kitchen operations, inventory, deliveries, reviews, sales, and staffing on an accelerated 150× clock, and drifts into one of five operational scenarios (`kitchen_bottleneck`, `delivery_delay`, `customer_complaints`, `sales_dip`, `staffing_shortage`) so a demo session produces meaningful, correlated incidents within minutes.

---

## Dashboards

Dashboards consume **incidents**, not raw metrics. The Streamlit frontend ships a domain-agnostic **Executive** dashboard (open incidents, early warnings, resources at risk, workforce utilization, incidents-by-department) plus per-department pages that the adapter's declared departments and derived views drive.

---

## Event Ingestion

| Source | Status |
|---|---|
| Simulator (`adapter.tick()`) | ✅ built-in |
| REST API (`POST /events`) | ✅ built-in |
| GitHub webhooks | 🚧 Phase 2 |
| Slack notifications | 🚧 Phase 2 |
| Kafka / Prometheus / PostgreSQL LISTEN-NOTIFY / CloudWatch / IoT | 🚧 roadmap |

Every source normalizes into the same `Event` object before touching the World State.

---

## Getting Started

```bash
# 1. Install dependencies
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Configure (optional)
cp .env.example .env
# add a GROQ_API_KEY to enable LLM-powered correlation (optional)

# 3. Start the backend
uvicorn core.api:app --reload --port 8000

# 4. Start the dashboards (separate terminal)
streamlit run frontend/app.py
```

Open http://localhost:8501 for the Executive dashboard; the six department pages appear in the sidebar. The backend serves the API at http://localhost:8000 (docs at `/docs`).

### API surface

| Endpoint | Purpose |
|---|---|
| `GET /health` | status, `llm_enabled`, active adapter |
| `GET /world-state` | live Operational World State snapshot |
| `GET /departments` | adapter-declared departments |
| `GET /observations` | recent watcher observations |
| `GET /incidents` | incidents (filter by `?department=`) |
| `GET /predictions` | early warnings (filter by `?department=`) |
| `POST /events` | ingest a normalized event |
| `POST /incidents/{id}/ack` | acknowledge an incident |
| `POST /incidents/{id}/resolve` | resolve an incident |

---

## Project Structure

```
watchtower/
├── core/                     # The framework — no domain terminology
│   ├── api.py                # FastAPI app + REST ingestion
│   ├── orchestrator.py       # Runtime: wires an adapter into the pipeline
│   ├── world_state.py        # Operational World State (typed, thread-safe)
│   ├── events.py             # Event model + handler registry
│   ├── watchers.py           # spec-driven generic watcher engine
│   ├── predictions.py        # leading-indicator early warnings
│   ├── supervisor.py         # LLM + deterministic correlation
│   ├── routing.py            # Incident Manager + Notifier protocol
│   ├── adapter.py            # DomainAdapter extension contract
│   ├── models.py             # typed generic concepts + message types
│   └── config.py             # env-driven configuration
├── adapters/
│   ├── __init__.py           # adapter registry + get_adapter()
│   └── restaurant/           # reference adapter (entities, simulator,
│                             #   handlers, specs, adapter)
├── frontend/                 # Streamlit dashboards (Executive + departments)
├── tests/                    # pytest suite
├── main.py                   # dev entrypoint (uvicorn core.api:app)
├── requirements.txt
└── .env.example
```

---

## Testing

```bash
pytest
```

The suite covers world-state event application, watcher emission/cooldown, supervisor fallback correlation, incident-manager dedup + lifecycle, predictive ETA math, the restaurant adapter smoke test, and the API (via `create_app(start_background_loop=False)`).

---

## Roadmap

- **GitHub engineering adapter** — webhook ingestion → normalize CI/deploy events → world state → watchers → Supervisor → Slack notification; a deployment failure or repeated CI failure becomes a correlated operational incident.
- **Real-world integrations** — Kafka, Prometheus, PostgreSQL `LISTEN/NOTIFY`, CloudWatch, IoT.
- **More reference adapters** — warehouse, hospital, manufacturing, retail, cloud infrastructure.
- **Incident persistence** — durable storage behind the Incident Manager.
