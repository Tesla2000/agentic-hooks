# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "pydantic-settings>=2"]
# ///

import ast
from pathlib import Path

from agentic_hooks.hooks._edit_hook import EditHook


class PublicClassHook(EditHook):
    max_public_classes: int = 1

    async def _check(self, path: Path, source: str) -> str:
        names = self._find_public_class_names(source)
        if len(names) <= self.max_public_classes:
            return ""
        listed = ", ".join(names)
        return (
            f"Blocked: {path} would define {len(names)} public classes "
            f"({listed}); the limit is {self.max_public_classes} per module. "
            "Put each extra class in its own module.\n"
        )

    @staticmethod
    def _find_public_class_names(source: str) -> tuple[str, ...]:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return ()
        return tuple(
            node.name
            for node in tree.body
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
        )
