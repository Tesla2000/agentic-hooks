# ruff: file-ignore[implicit-namespace-package]

import ast
import hashlib
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class SourceNormalizer(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    @staticmethod
    def parse(source: str) -> ast.Module | SyntaxError | ValueError:
        try:
            return ast.parse(source)
        except (SyntaxError, ValueError) as exc:
            return exc

    @staticmethod
    def digest(model: str, normalized: str) -> str:
        return hashlib.sha256(f"{model}\0{normalized}".encode()).hexdigest()
