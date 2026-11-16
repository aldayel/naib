"""Generate prompts/tools.v1.json from the tool input models. Never edit that file by hand.

Usage: python scripts/generate_tool_schemas.py
"""

import json
from pathlib import Path

from naib.agent.schemas import ANSWER_MODELS, finish_schema
from naib.tools.registry import TOOLS_VERSION, tool_schemas

OUTPUT = Path(__file__).parents[1] / "prompts" / "tools.v1.json"


def main() -> None:
    document = {
        "version": TOOLS_VERSION,
        "generated_by": "scripts/generate_tool_schemas.py",
        "tools": tool_schemas(),
        "finish": {use_case: finish_schema(use_case) for use_case in ANSWER_MODELS},
    }
    OUTPUT.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT} ({len(document['tools'])} tools)")


if __name__ == "__main__":
    main()
