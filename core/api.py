import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from core.config import ACTIVE_ADAPTER, LLM_ENABLED
from core.models import Event
from core.orchestrator import Runtime, tick_loop
from core.world_state import OperationalWorldState

logger = logging.getLogger("watchtower.api")


def create_app(start_background_loop: bool = True, llm_enabled: bool = LLM_ENABLED) -> FastAPI:
    """Build the FastAPI application for the configured active adapter.

    ``start_background_loop=False`` is used by tests so the infinite tick loop
    doesn't run while asserting on state.
    """
    from adapters import get_adapter

    adapter = get_adapter(ACTIVE_ADAPTER)
    runtime = Runtime(adapter, llm_enabled=llm_enabled)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = None
        if start_background_loop:
            task = asyncio.create_task(tick_loop(runtime))
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(
        title="Watchtower — Agentic Operational Intelligence Framework",
        description=f"Active adapter: {adapter.display_name}",
        lifespan=lifespan,
    )
    app.state.runtime = runtime  # lets tests drive ticks and assert on state

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health():
        return {"status": "ok", "llm_enabled": runtime.supervisor.has_llm, "adapter": adapter.name}

    @app.get("/world-state")
    def get_world_state():
        snapshot = runtime.world_state.snapshot()
        snapshot["clock"] = adapter.clock()
        return adapter.augment_snapshot(snapshot)

    @app.get("/observations")
    def get_observations(limit: int = 30):
        items = sorted(runtime.recent_observations, key=lambda o: o.timestamp, reverse=True)
        return [o.model_dump() for o in items[:limit]]

    @app.get("/incidents")
    def get_incidents(limit: int = 50, department: str | None = None):
        items = runtime.incident_manager.list_incidents(limit=limit)
        if department:
            items = [i for i in items if department in i.affected_departments]
        return [i.model_dump() for i in items]

    @app.get("/predictions")
    def get_predictions(limit: int = 20, department: str | None = None):
        items = sorted(runtime.recent_predictions, key=lambda p: p.timestamp, reverse=True)
        if department:
            items = [p for p in items if p.watcher == department]
        return [p.model_dump() for p in items[:limit]]

    @app.get("/departments")
    def get_departments():
        return [d.model_dump() for d in adapter.departments]

    @app.post("/events")
    def ingest_event(event: Event):
        """REST ingestion source: a normalized Event enters the World State."""
        if not runtime.world_state.can_handle(event.type):
            raise HTTPException(status_code=400, detail=f"Unknown event type: {event.type}")
        runtime.world_state.apply_event(event)
        return {"status": "accepted", "type": event.type}

    @app.post("/incidents/{incident_id}/ack")
    def ack_incident(incident_id: str):
        incident = runtime.incident_manager.acknowledge(incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        return incident.model_dump()

    @app.post("/incidents/{incident_id}/resolve")
    def resolve_incident(incident_id: str):
        incident = runtime.incident_manager.resolve(incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        return incident.model_dump()

    return app


app = create_app()
