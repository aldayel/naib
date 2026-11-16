"""The tool allow-list. The harness executes a tool only if its name is a key of ``TOOLS``."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from naib.tools import (
    ask_lawyer,
    compute_deadline,
    get_article,
    get_judgment,
    judgments_citing,
    search_judgments,
    search_law,
)
from naib.tools.base import ToolContext, ToolInput, ToolResult, error_result

TOOLS_VERSION = "tools.v1"


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_model: type[ToolInput]
    run: Callable[[ToolContext, Any], ToolResult]

    def schema(self) -> dict[str, Any]:
        """The LLM-facing declaration, generated from the input model."""
        parameters = self.input_model.model_json_schema()
        parameters.pop("title", None)
        return {"name": self.name, "description": self.description, "parameters": parameters}


def _tool(module: Any) -> Tool:
    name = module.__name__.rsplit(".", 1)[-1]
    return Tool(name, module.DESCRIPTION, module.Input, module.run)


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in map(
        _tool,
        (
            search_law,
            get_article,
            search_judgments,
            get_judgment,
            judgments_citing,
            compute_deadline,
            ask_lawyer,
        ),
    )
}


def tool_schemas() -> list[dict[str, Any]]:
    return [tool.schema() for tool in TOOLS.values()]


def execute(ctx: ToolContext, name: str, arguments: dict[str, Any]) -> ToolResult:
    """Run one tool call: allow-list check, argument validation, execution.

    Every failure comes back as a structured error result, never as an exception, so the
    agent can read it and recover.
    """
    tool = TOOLS.get(name)
    if tool is None:
        return error_result("unknown_tool", allowed=sorted(TOOLS))
    try:
        args = tool.input_model.model_validate(arguments)
    except ValidationError as error:
        problems = [
            {"field": ".".join(str(part) for part in item["loc"]), "problem": item["msg"]}
            for item in error.errors()
        ]
        return error_result("invalid_arguments", problems=problems)
    return tool.run(ctx, args)
