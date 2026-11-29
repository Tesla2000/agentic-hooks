# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2"]
# ///

import ast
import sys
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from edit_payload.edit_preview import EditPreview
from edit_payload.hook_input import HookInput
from edit_payload.project_paths import ProjectPaths
from edit_payload.tool_input import ToolInput


class PublicClassHook(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    MAX_PUBLIC_CLASSES: ClassVar[int] = 1
    EXIT_BLOCK: ClassVar[int] = 2

    @classmethod
    def run(cls, raw: str) -> int:
        message = cls._message(raw)
        if not message:
            return 0
        sys.stderr.write(message)
        return cls.EXIT_BLOCK

    @classmethod
    def _message(cls, raw: str) -> str:
        payload = EditPreview.parse(raw)
        if not isinstance(payload, HookInput):
            return ""
        return cls._violation_in(payload.tool_input)

    @classmethod
    def _violation_in(cls, tool: ToolInput) -> str:
        path = Path(tool.file_path)
        if path.suffix != ".py" or ProjectPaths.is_test_file(path):
            return ""
        return cls._violation(path, EditPreview.resulting_source(tool))

    @classmethod
    def _violation(cls, path: Path, source: str) -> str:
        names = cls._public_class_names(source)
        if len(names) <= cls.MAX_PUBLIC_CLASSES:
            return ""
        listed = ", ".join(names)
        return (
            f"Blocked: {path} would define {len(names)} public classes "
            f"({listed}); the limit is {cls.MAX_PUBLIC_CLASSES} per module. "
            "Put each extra class in its own module.\n"
        )

    @staticmethod
    def _public_class_names(source: str) -> tuple[str, ...]:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return ()
        return tuple(
            node.name
            for node in tree.body
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
        )


if __name__ == "__main__":
    raise SystemExit(PublicClassHook.run(sys.stdin.read()))
