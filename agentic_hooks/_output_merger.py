from collections.abc import Collection

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class _HookOutput(BaseModel):
    """One JSON object a hook printed. Fields other than the message are kept."""

    model_config = ConfigDict(frozen=True, extra="allow")

    system_message: str = Field(default="", alias="systemMessage")


class OutputMerger(BaseModel):
    """Joins the JSON objects of several hooks into the one Claude Code reads.

    Claude Code parses the whole of stdout as one object, so two hooks that each
    print their own leave it unreadable. Output that is not all JSON objects is
    left as it is.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    def merge(self, output: str) -> str:
        lines = output.splitlines()
        if len(lines) < 2:
            return output
        try:
            outputs = tuple(_HookOutput.model_validate_json(line) for line in lines)
        except ValidationError:
            return output
        return f"{self._combine(outputs)}\n"

    @staticmethod
    def _combine(outputs: Collection[_HookOutput]) -> str:
        fields = {
            name: value
            for printed in outputs
            for name, value in printed.model_dump(
                by_alias=True, exclude_unset=True
            ).items()
        }
        message = "\n".join(
            printed.system_message for printed in outputs if printed.system_message
        )
        if message:
            fields["systemMessage"] = message
        return _HookOutput.model_validate(fields).model_dump_json(
            by_alias=True, exclude_unset=True
        )
