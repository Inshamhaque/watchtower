import pytest

from adapters import get_adapter
from core.orchestrator import Runtime


@pytest.fixture(scope="function")
def runtime():
    """A wired Runtime over the restaurant adapter with the LLM disabled, so
    tests exercise the deterministic path and never touch the network."""
    return Runtime(get_adapter("restaurant"), llm_enabled=False)


@pytest.fixture(scope="function")
def world_state(runtime):
    return runtime.world_state


@pytest.fixture(scope="function")
def adapter():
    return get_adapter("restaurant")


@pytest.fixture(scope="function")
def supervisor(runtime):
    return runtime.supervisor


@pytest.fixture(scope="function")
def incident_manager(runtime):
    return runtime.incident_manager


@pytest.fixture(scope="function")
def engine(runtime):
    return runtime.watcher_engine
