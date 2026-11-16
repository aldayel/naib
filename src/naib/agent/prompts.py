"""Load versioned prompts from ``prompts/``. The version is stored on every run."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).parents[3] / "prompts"
PROMPT_VERSION = "v1"
_HEADER_RE = re.compile(r"\A<!--.*?-->\s*", re.DOTALL)


@lru_cache
def load_prompt(name: str, version: str = PROMPT_VERSION) -> str:
    """Return the body of ``prompts/<name>.<version>.md`` without its comment header."""
    text = (PROMPTS_DIR / f"{name}.{version}.md").read_text(encoding="utf-8")
    return _HEADER_RE.sub("", text).strip()


@lru_cache
def use_case_instructions(use_case: str, version: str = PROMPT_VERSION) -> str:
    blocks = re.split(r"^## (UC-\d)\s*$", load_prompt("use_cases", version), flags=re.MULTILINE)
    table = dict(zip(blocks[1::2], blocks[2::2], strict=True))
    return table[use_case].strip()


def system_prompt(use_case: str, tool_call_budget: int, version: str = PROMPT_VERSION) -> str:
    return (
        load_prompt("agent_system", version)
        .replace("{TOOL_CALL_BUDGET}", str(tool_call_budget))
        .replace("{USE_CASE_INSTRUCTIONS}", use_case_instructions(use_case, version))
    )
