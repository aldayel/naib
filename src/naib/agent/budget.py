"""Run budgets. The harness, not the model, decides when a run must stop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Budget:
    tool_calls: int
    tokens: int
    wall_clock_seconds: int

    def tool_calls_left(self, state: dict[str, Any]) -> int:
        return self.tool_calls - int(state.get("tool_calls_used", 0))

    def tokens_low(self, state: dict[str, Any]) -> bool:
        """True once 75% of the token budget is spent: only ``finish`` is offered from then on.

        Without this, a run that reaches the token budget stops with nothing to show; the
        remaining quarter pays for the final answer and its one repair round.
        """
        return int(state.get("tokens_used", 0)) * 4 >= self.tokens * 3

    def exhausted(self, state: dict[str, Any]) -> str | None:
        """Return which hard budget ended the run, or None while the run may continue.

        The tool-call budget is not listed here: reaching it does not stop the run at once,
        it leaves the model one turn in which only ``finish`` is offered.
        """
        if int(state.get("tokens_used", 0)) >= self.tokens:
            return "token_budget"
        if int(state.get("elapsed_ms", 0)) >= self.wall_clock_seconds * 1000:
            return "wall_clock_budget"
        return None
