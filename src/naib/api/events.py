"""In-memory event stream per run, for the live trace (SSE).

Single process, single local user: a dictionary of event lists is enough. The durable record
is the ``tool_calls`` table; these events only make the trace appear while the run is going.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Any

_TERMINAL = {"completed", "paused", "failed", "awaiting_approval"}


class EventBus:
    def __init__(self) -> None:
        self._events: dict[str, list[dict[str, Any]]] = {}
        self._condition = threading.Condition()

    def publish(self, run_id: str, event: dict[str, Any]) -> None:
        with self._condition:
            self._events.setdefault(run_id, []).append(event)
            self._condition.notify_all()

    def reopen(self, run_id: str) -> None:
        """Forget earlier events of a run that is about to continue (resume, next section)."""
        with self._condition:
            self._events[run_id] = []

    def stream(self, run_id: str, timeout: float = 600.0) -> Iterator[dict[str, Any]]:
        """Yield the events of one run from the start until a terminal event."""
        index = 0
        while True:
            with self._condition:
                events = self._events.setdefault(run_id, [])
                if index >= len(events) and not self._condition.wait(timeout):
                    return
                batch = events[index:]
                index = len(events)
            for event in batch:
                yield event
                if event.get("type") in _TERMINAL:
                    return


bus = EventBus()
