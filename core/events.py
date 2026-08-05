from typing import Callable, Dict, Optional


class EventRegistry:
    """Maps normalized event type -> handler(state, event).

    Handlers are registered by the active adapter at wiring time. The World
    State consults this registry on every ``apply_event``; unknown event types
    are ignored.
    """

    def __init__(self):
        self._handlers: Dict[str, Callable] = {}

    def register_many(self, handlers: Dict[str, Callable]) -> None:
        self._handlers.update(handlers)

    def has(self, event_type: str) -> bool:
        return event_type in self._handlers

    def get(self, event_type: str) -> Optional[Callable]:
        return self._handlers.get(event_type)
