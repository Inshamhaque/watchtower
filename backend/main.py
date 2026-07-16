import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager

# Allow `python main.py` from inside backend/ as well as `uvicorn backend.main:app`
# from the project root — both need the project root on sys.path for the
# `backend.*` absolute imports below to resolve.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.agents import incident_manager
from backend.config import LLM_ENABLED
from backend.orchestrator import recent_observations, recent_predictions, tick_loop
from backend.world_state import world_state

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup: kick off the background simulation/watcher/supervisor loop
    task = asyncio.create_task(tick_loop())
    try:
        yield
    finally:
        # shutdown: cancel the loop cleanly
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Restaurant Operations Watchtower", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "llm_enabled": LLM_ENABLED}


@app.get("/world-state")
def get_world_state():
    return world_state.snapshot()


@app.get("/observations")
def get_observations(limit: int = 30):
    items = sorted(recent_observations, key=lambda o: o.timestamp, reverse=True)
    return [o.model_dump() for o in items[:limit]]


@app.get("/incidents")
def get_incidents(limit: int = 50, department: str | None = None):
    items = incident_manager.list_incidents(limit=limit)
    if department:
        items = [i for i in items if department in i.affected_departments]
    return [i.model_dump() for i in items]


@app.get("/predictions")
def get_predictions(limit: int = 20, department: str | None = None):
    items = sorted(recent_predictions, key=lambda p: p.timestamp, reverse=True)
    if department:
        items = [p for p in items if p.watcher == department]
    return [p.model_dump() for p in items[:limit]]


if __name__ == "__main__":
    # Lets you run this with `python main.py` from inside backend/, in addition to
    # the recommended `uvicorn backend.main:app --reload` from the project root.
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
