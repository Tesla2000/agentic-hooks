"""The README documents every hook, and its examples still build."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from agentic_hooks.hooks._hook import Hook
from agentic_hooks.hooks._hook_type import HookType
from agentic_hooks.hooks.factory import HookFactory

_ROOT = Path(__file__).resolve().parent.parent
_README = (_ROOT / "README.md").read_text(encoding="utf-8")
_CONFIGS = tuple((_ROOT / "hooks" / "configs").glob("*.json"))
_HOOKS_SECTION = re.compile(r"^## Hooks\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
_HOOK_HEADING = re.compile(
    r"^### (\S+)\n(.*?)(?=^### |^## |\Z)", re.MULTILINE | re.DOTALL
)
_JSON_BLOCK = re.compile(r"```json\n(.*?)```", re.DOTALL)


def _hook_sections() -> dict[str, str]:
    """Each hook heading in the Hooks section, mapped to the text under it."""
    match = _HOOKS_SECTION.search(_README)
    assert match is not None, "README has no '## Hooks' section"
    return {
        heading.group(1): heading.group(2)
        for heading in _HOOK_HEADING.finditer(match.group(1))
    }


def _types_in(config: object) -> Iterator[str]:
    """Every hook type in a config, including the children of parallel runners."""
    if isinstance(config, dict):
        if isinstance(config.get("type"), str):
            yield config["type"]
        for value in config.values():
            yield from _types_in(value)
    elif isinstance(config, list):
        for item in config:
            yield from _types_in(item)


class TestReadme:
    @pytest.mark.parametrize("hook_type", list(HookType), ids=lambda t: t.value)
    def test_every_hook_type_has_a_section(self, hook_type: HookType) -> None:
        assert hook_type.value in _hook_sections()

    def test_every_section_names_a_real_hook_type(self) -> None:
        names = set(_hook_sections())
        known = {hook_type.value for hook_type in HookType}
        assert names <= known, f"sections for unknown hooks: {sorted(names - known)}"

    @pytest.mark.parametrize("hook_type", list(HookType), ids=lambda t: t.value)
    def test_example_config_builds_the_hook(self, hook_type: HookType) -> None:
        section = _hook_sections()[hook_type.value]
        block = _JSON_BLOCK.search(section)
        assert block is not None, f"'{hook_type.value}' has no ```json example"
        config = json.loads(block.group(1))
        assert config["type"] == hook_type.value
        assert isinstance(HookFactory().create_hook(config), Hook)

    @pytest.mark.parametrize("config_path", _CONFIGS, ids=lambda p: p.name)
    def test_shipped_configs_are_documented(self, config_path: Path) -> None:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        documented = set(_hook_sections())
        undocumented = set(_types_in(config)) - documented
        assert not undocumented, f"{config_path.name} uses undocumented hooks"
