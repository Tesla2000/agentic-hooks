import ast

from pydantic import BaseModel, ConfigDict


class SourceNormalizer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    def normalize(self, source: str) -> str:
        """Python source without formatting or comments. Source that does not parse is returned unchanged."""
        try:
            return ast.unparse(ast.parse(source))
        except (SyntaxError, ValueError):
            return source
