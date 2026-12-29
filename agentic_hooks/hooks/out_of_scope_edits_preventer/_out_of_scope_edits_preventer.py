# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic-settings>=2"]
# ///
"""PreToolUse hook: restrict file edits by the role in the session title.

Settings come from the constructor (the JSON config). The project directory
defaults to CLAUDE_PROJECT_DIR. ``rules`` is a list of RoleRule; pass it to
the constructor to change the defaults.
"""

import os
import sys
from pathlib import Path
from typing import Literal

from claude_code_payloads import HookPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._edit_preview import AnyEditPayload, EditPreview
from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks._session_role import SessionRole
from agentic_hooks.hooks.out_of_scope_edits_preventer._role_rule import RoleRule
from agentic_hooks.hooks.out_of_scope_edits_preventer._role_rule_matcher import (
    RoleRuleMatcher,
)

_TESTS = "tests"
_UNIT = "unit"

DEFAULT_RULES: tuple[RoleRule, ...] = (
    RoleRule(
        role=SessionRole.IMPLEMENTATION,
        prefix=(_TESTS,),
        only_inside=False,
        message=(
            f"Blocked: the implementation role may not modify {_TESTS}/. "
            "Tests are the spec. Change production code instead, and report "
            "any test that looks wrong without editing it."
        ),
    ),
    RoleRule(
        role=SessionRole.TEST_TDD,
        prefix=(_TESTS, _UNIT),
        only_inside=True,
        message=(
            "Blocked: test-tdd sessions may only modify files under "
            f"{_TESTS}/{_UNIT}/. Leave production code and other test "
            "folders alone and report what needs changing."
        ),
    ),
    RoleRule(
        role=SessionRole.TEST,
        prefix=(_TESTS,),
        only_inside=True,
        message=(
            f"Blocked: the test role may only modify files under {_TESTS}/. "
            "Leave production code alone and report what needs changing."
        ),
    ),
)


class OutOfScopeEditsPreventer(Hook):
    project_dir: Path = Field(
        default_factory=lambda: Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())),
    )
    config_dir: str = ".claude"
    rules: tuple[RoleRule, ...] = DEFAULT_RULES
    session_role: SessionRole = Field(default_factory=SessionRole)
    rule_matcher: RoleRuleMatcher = Field(default_factory=RoleRuleMatcher)

    async def _run(
        self, payload: HookPayload
    ) -> Literal[ClaudeExitCode.SUCCESS, ClaudeExitCode.BLOCKING_ERROR]:
        if not isinstance(payload, AnyEditPayload):
            return ClaudeExitCode.SUCCESS
        reason = self.find_block_reason(payload)
        if not reason:
            return ClaudeExitCode.SUCCESS
        sys.stderr.write(reason)
        return ClaudeExitCode.BLOCKING_ERROR

    def find_block_reason(self, payload: AnyEditPayload) -> str:
        parts = self._split_relative_parts(EditPreview(payload=payload).path)
        role = self.session_role.find_role(
            payload.session_id, Path(payload.transcript_path)
        )
        rule = next((rule for rule in self.rules if rule.role == role), None)
        exempt = parts[:1] == (self.config_dir,)
        return (
            rule.message
            if rule is not None
            and not exempt
            and self.rule_matcher.is_blocking(rule, parts)
            else ""
        )

    def _split_relative_parts(self, file_path: Path) -> tuple[str, ...]:
        project = self.project_dir.resolve()
        target = (project / file_path).resolve()
        if not target.is_relative_to(project):
            return ()
        return target.relative_to(project).parts
