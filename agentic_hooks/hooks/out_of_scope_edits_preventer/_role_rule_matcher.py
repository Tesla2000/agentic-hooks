from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks.out_of_scope_edits_preventer._role_rule import RoleRule


class RoleRuleMatcher(BaseModel):
    """Decides whether a rule blocks an edit to a file, by the file's parts."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def is_blocking(self, rule: RoleRule, parts: Sequence[str]) -> bool:
        inside = parts[: len(rule.prefix)] == rule.prefix
        return inside != rule.only_inside
