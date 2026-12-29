from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.check_public_classes import PublicClassHook
from tests import payloads

_TWO_PUBLIC = "class One:\n    pass\n\n\nclass Two:\n    pass\n"
_ONE_PUBLIC = "class One:\n    pass\n\n\nclass _Two:\n    pass\n"


class TestPublicClassHook:
    async def test_blocks_a_write_with_too_many_public_classes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        payload = payloads.write(tmp_path / "m.py", _TWO_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.BLOCKING_ERROR
        err = capsys.readouterr().err
        assert "would define 2 public classes (One, Two)" in err
        assert "the limit is 1 per module" in err

    async def test_allows_one_public_class_and_private_ones(
        self, tmp_path: Path
    ) -> None:
        payload = payloads.write(tmp_path / "m.py", _ONE_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_limit_is_configurable(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "m.py", _TWO_PUBLIC)
        hook = PublicClassHook(max_public_classes=2)
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS

    async def test_source_that_does_not_parse_passes(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "m.py", "class (:\n")
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_edit_is_judged_on_the_resulting_file(self, tmp_path: Path) -> None:
        file = tmp_path / "m.py"
        file.write_text(_ONE_PUBLIC)
        payload = payloads.edit(file, "class _Two", "class Two")
        assert await PublicClassHook().run(payload) == ClaudeExitCode.BLOCKING_ERROR

    async def test_test_files_are_exempt(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "tests" / "m.py", _TWO_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_other_suffixes_are_exempt(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "m.txt", _TWO_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_other_events_are_ignored(self) -> None:
        assert await PublicClassHook().run(payloads.stop()) == ClaudeExitCode.SUCCESS
