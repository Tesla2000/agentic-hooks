# ruff: file-ignore[implicit-namespace-package]

from pathlib import Path
from typing import ClassVar

from hook_input import HookInput
from pydantic import BaseModel, ConfigDict, ValidationError
from replacement import Replacement
from tool_input import ToolInput


class EditPreview(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    @staticmethod
    def parse(raw: str) -> HookInput | ValidationError:
        try:
            return HookInput.model_validate_json(raw)
        except ValidationError as exc:
            return exc

    @classmethod
    def resulting_source(cls, tool: ToolInput) -> str:
        if tool.content is not None:
            return tool.content
        text = cls._current_text(Path(tool.file_path))
        if text is None:
            return ""
        return cls._apply(text, cls._replacements(tool))

    @staticmethod
    def _current_text(path: Path) -> str | None:
        try:
            return path.read_text(encoding="utf-8") if path.is_file() else None
        except (OSError, UnicodeDecodeError):
            return None

    @staticmethod
    def _replacements(tool: ToolInput) -> tuple[Replacement, ...]:
        if tool.edits:
            return tool.edits
        if tool.old_string is None:
            return ()
        return (
            Replacement(
                old_string=tool.old_string,
                new_string=tool.new_string,
                replace_all=tool.replace_all,
            ),
        )

    @staticmethod
    def _apply(text: str, replacements: tuple[Replacement, ...]) -> str:
        for replacement in replacements:
            if replacement.old_string not in text:
                return ""
            text = text.replace(
                replacement.old_string,
                replacement.new_string,
                replacement.count,
            )
        return text
