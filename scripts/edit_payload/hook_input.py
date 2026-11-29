from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from edit_payload.tool_input import ToolInput


class HookInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="ignore"
    )

    tool_input: ToolInput = Field(default_factory=ToolInput)
