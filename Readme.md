# Watchtower

> **An Agentic Operations Intelligence Framework**

Watchtower is a **domain-agnostic AI operations monitoring framework** that continuously observes a live operational environment, detects meaningful changes through specialized watcher agents, correlates related signals into actionable incidents, and routes them to the appropriate stakeholders.

The current implementation demonstrates the framework using a **restaurant sandbox**, but the architecture is intentionally designed to be reusable across any operational environment such as warehouses, hospitals, manufacturing plants, retail stores, logistics systems, or cloud infrastructure.

Unlike traditional dashboards that require users to inspect metrics manually, Watchtower continuously watches the environment and proactively surfaces operational intelligence before issues escalate.

---

## Vision

Watchtower treats every operational environment as a **living world**.

Instead of polling individual databases or asking users to request reports, the system maintains a continuously evolving **World State** that represents the current condition of the business.

Specialized watcher agents continuously observe this shared state.

Whenever meaningful changes occur, they generate observations.

A Supervisor Agent correlates these observations into incidents, while an Incident Manager determines how those incidents should be communicated throughout the organization.

The result is an autonomous operational intelligence platform rather than a traditional analytics dashboard.

---

# Current Demonstration

The current sandbox models a restaurant.

The framework continuously simulates:

* Orders
* Inventory
* Kitchen operations
* Deliveries
* Customer reviews
* Sales
* Staffing

Although the demo focuses on restaurant operations, **the framework itself is not restaurant-specific.**

Replacing the restaurant simulator with another event source (warehouse events, hospital systems, IoT sensors, cloud metrics, etc.) requires little or no change to the monitoring pipeline.

---

# Technology Stack

### Backend

* FastAPI
* LangGraph
* LangChain
* Groq LLM
* SQLite

### Frontend

* Streamlit (multi-page dashboards)

### AI

* LangGraph
* LangChain
* Groq

---

# Architecture

```
                    Restaurant Sandbox
             (Current Demonstration Environment)

 Orders │ Inventory │ Kitchen │ Delivery │ Reviews │ Staffing │ Sales

                           │
                     Generates Events

                           ▼

                  Event Generation Layer

                           ▼

                World State Engine
         (Single Source of Truth)

        Every event mutates the shared World State.

                           ▼

──────────────────────────────────────────────────────────────

                 Watcher Agents

Inventory Watcher

Kitchen Watcher

Delivery Watcher

Customer Experience Watcher

Sales Watcher

Staffing Watcher

Each watcher continuously observes the SAME World State.

Responsibilities:

• Monitor one operational domain

• Detect anomalies

• Compute deterministic metrics

• Produce structured observations

Watchers NEVER communicate with users.

Watchers NEVER call the LLM.

──────────────────────────────────────────────────────────────

                           ▼

                  Supervisor Agent

Receives observations from every watcher.

Responsibilities:

• Correlate related observations

• Identify root causes

• Merge duplicate symptoms

• Estimate severity

• Estimate confidence

• Produce a standardized Incident

This is the only reasoning layer.

──────────────────────────────────────────────────────────────

                           ▼

                  Incident Manager

Responsible for operational orchestration.

No AI reasoning occurs here.

Responsibilities:

• Deduplicate incidents

• Route incidents

• Determine affected departments

• Manage incident lifecycle

• Control notification flow

──────────────────────────────────────────────────────────────

                           ▼

                 Department Dashboards

Manager Dashboard

Kitchen Dashboard

Inventory Dashboard

Delivery Dashboard

Customer Support Dashboard

Marketing & Sales Dashboard

Staffing Dashboard

Each dashboard receives only incidents relevant to its own department.
```

---

# Core Design Principle

The architecture intentionally separates **computation** from **reasoning**.

Deterministic code computes facts.

The LLM explains those facts.

For example:

Deterministic logic computes:

* Average prep time
* Inventory remaining
* Delivery delays
* Refund percentage
* Revenue trends
* Staffing utilization

The Supervisor Agent reasons about those metrics:

* What is happening?
* Why is it happening?
* Which observations are related?
* Which departments are affected?
* What should be done next?

This keeps operational metrics reliable while allowing the LLM to focus on higher-level reasoning.

---

# World State

The World State is the heart of the framework.

It is the **single source of truth** shared by every agent.

Instead of every watcher querying different databases independently, every watcher observes the same evolving representation of the environment.

```
Restaurant Sandbox

↓

Events

↓

World State Updated

↓

All Watchers Observe

↓

Observations

↓

Supervisor Correlates

↓

Incident

↓

Incident Manager Routes

↓

Department Dashboard
```

This architecture makes the monitoring system scalable, consistent, and extensible.

---

# How It Works

## 1. Environment Simulation

`backend/event_generator.py`

The simulator continuously generates realistic restaurant activity.

Examples include:

* Orders placed
* Inventory consumption
* Kitchen delays
* Deliveries
* Customer reviews
* Revenue updates
* Staffing changes

The simulator periodically enters operational scenarios such as:

* Kitchen bottleneck
* Delivery delays
* Customer complaint spike
* Staffing shortage
* Sales dip

before naturally recovering.

---

## 2. World State Engine

`backend/world_state.py`

Every event updates a centralized World State.

This becomes the shared operational context for every watcher.

No watcher owns data.

No watcher queries other watchers.

Every watcher simply observes the latest World State.

---

## 3. Watcher Agents

`backend/watchers.py`

Six specialized watcher agents continuously monitor the World State.

Current watchers:

* Inventory
* Kitchen
* Delivery
* Customer Experience
* Sales
* Staffing

Each watcher:

* Detects anomalies
* Computes deterministic metrics
* Produces structured observations

No LLM calls occur at this stage.

---

## 4. Observation Correlation

`backend/orchestrator.py`

Observations from different watchers are grouped before reaching the Supervisor.

Related operational signals are merged.

For example:

Inventory shortage

*

Kitchen slowdown

↓

Single operational incident

instead of two unrelated alerts.

This prevents noisy AI reasoning and improves root-cause detection.

---

## 5. Supervisor Agent

`backend/agents.py`

The Supervisor Agent is responsible for reasoning.

It receives grouped observations and correlates them into a single operational incident.

Responsibilities include:

* Root cause analysis
* Severity estimation
* Confidence estimation
* Department identification
* Recommendation generation

When a Groq API key is unavailable, deterministic rule-based correlation is used so the framework remains fully functional.

---

## 6. Incident Manager

The Incident Manager manages operational communication.

Responsibilities include:

* Deduplication
* Incident routing
* Notification lifecycle
* Department assignment

It deliberately performs **no reasoning**.

It simply orchestrates how incidents move through the organization.

---

## 7. Department Dashboards

Each department receives a focused operational view.

Examples:

Manager Dashboard

* Global overview
* Active incidents
* Cross-department health

Kitchen Dashboard

* Kitchen incidents
* Prep time alerts
* Throughput

Inventory Dashboard

* Stock warnings
* Consumption anomalies

Delivery Dashboard

* Delivery delays
* Route issues

Customer Support Dashboard

* Complaint spikes
* Refund trends

Marketing & Sales Dashboard

* Revenue anomalies
* Promotion performance

Staffing Dashboard

* Shift imbalance
* Staffing shortages

---

# Setup

```bash
pip install -r requirements.txt

cp .env.example .env

# Add your GROQ_API_KEY

# https://console.groq.com
```

---

# Running

Backend

```bash
uvicorn backend.main:app --reload --port 8000
```

Frontend

```bash
streamlit run frontend/app.py
```

Open:

http://localhost:8501

The simulation begins automatically.

No manual setup is required.

---

# Project Structure

```
backend/

  world_state.py
      Central World State engine
      (single source of truth)

  event_generator.py
      Restaurant sandbox simulation

  watchers.py
      Six specialized watcher agents

  orchestrator.py
      Event loop

      Generate

      →

      Update World State

      →

      Watch

      →

      Correlate

      →

      Route

  agents.py
      Supervisor Agent

      Incident Manager

  main.py
      FastAPI REST API

frontend/

  app.py
      Manager Dashboard

  common.py
      Shared rendering helpers

  pages/

      Kitchen

      Inventory

      Delivery

      Customer Support

      Marketing & Sales

      Staffing
```

---

# Why This Architecture?

Traditional monitoring systems surface raw metrics.

Traditional dashboards require humans to interpret those metrics.

Watchtower introduces an intermediate layer of autonomous reasoning.

Instead of asking:

> "What does this graph mean?"

the system continuously asks itself:

* Has anything important changed?
* Are multiple changes related?
* What is the underlying root cause?
* Who should know?
* What action should be recommended?

The result is an **AI-native operations monitoring framework** rather than simply another dashboard.

---

# Future Directions

Because the architecture revolves around a shared World State and domain-specific watchers, the framework can be adapted to many operational environments simply by replacing the sandbox.

Potential domains include:

* Warehouses
* Hospitals
* Manufacturing plants
* Logistics
* Retail operations
* Smart buildings
* Cloud infrastructure
* IoT environments

Only the event source and watcher implementations change.

The monitoring pipeline—World State → Watchers → Supervisor → Incident Manager → Department Dashboards—remains the same.
