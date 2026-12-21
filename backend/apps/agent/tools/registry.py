from __future__ import annotations

from apps.agent.domain.schemas import FinalAnswer
from apps.agent.llm.base import ToolSpec
from apps.agent.tools.action_tools import ACTION_TOOLS
from apps.agent.tools.base import Tool, inline_schema
from apps.agent.tools.read_tools import READ_TOOLS
from apps.agent.tools.staff_tools import STAFF_TOOLS

ALL_TOOLS: dict[str, type[Tool]] = {t.name: t for t in [*ACTION_TOOLS, *READ_TOOLS, *STAFF_TOOLS]}

FINAL_ANSWER_SPEC = ToolSpec(
    "final_answer",
    "Finish the turn: 1-3 short messages for the lead plus a disposition for every declared intent.",
    inline_schema(FinalAnswer.model_json_schema()),
)


def specs_for(names: list[str]) -> list[ToolSpec]:
    return [ALL_TOOLS[n].spec() for n in names if n in ALL_TOOLS] + [FINAL_ANSWER_SPEC]
