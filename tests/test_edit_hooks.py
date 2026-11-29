import json
from pathlib import Path
from unittest.mock import patch

import pytest
from check_public_classes import PublicClassHook
from class_kind import ClassKind
from dto_method_checker import DtoMethodChecker
from check_cache import CheckCache
from jev_classifier import JevClassifier
from pre_edit_dto_methods import PreEditDtoHook

_TWO_PUBLIC = "class One:\n    pass\n\n\nclass Two:\n    pass\n"
_ONE_PUBLIC = "class One:\n    pass\n\n\nclass _Helper:\n    pass\n"
_VALUE_HOLDER = (
    "class Resources:\n    wood: int\n\n"
    "    def total(self) -> int:\n        return self.wood\n"
)


def _write_payload(file_path: Path, content: str) -> str:
    return json.dumps(
        {
            "tool_name": "Write",
            "tool_input": {"file_path": str(file_path), "content": content},
        }
    )


class TestPublicClassHook:
    @staticmethod
    def test_two_public_classes_block(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        code = PublicClassHook.run(
            _write_payload(tmp_path / "src" / "m.py", _TWO_PUBLIC)
        )
        assert code == 2
        assert "2 public classes" in capsys.readouterr().err

    @staticmethod
    def test_private_class_does_not_count(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert (
            PublicClassHook.run(
                _write_payload(tmp_path / "m.py", _ONE_PUBLIC)
            )
            == 0
        )

    @staticmethod
    def test_non_python_file_is_ignored(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert (
            PublicClassHook.run(_write_payload(tmp_path / "m.md", _TWO_PUBLIC))
            == 0
        )

    @staticmethod
    def test_test_file_is_exempt(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert (
            PublicClassHook.run(
                _write_payload(tmp_path / "tests" / "t.py", _TWO_PUBLIC)
            )
            == 0
        )

    @staticmethod
    def test_invalid_payload_is_ignored() -> None:
        assert PublicClassHook.run("{not json") == 0

    @staticmethod
    def test_syntax_error_is_ignored(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert (
            PublicClassHook.run(
                _write_payload(tmp_path / "m.py", "class (:")
            )
            == 0
        )


class TestPreEditDtoHook:
    @staticmethod
    def test_data_class_with_method_blocks(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        hook = PreEditDtoHook(
            checker=DtoMethodChecker(cache=CheckCache(connection=None))
        )
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ):
            code = hook.run(
                _write_payload(tmp_path / "m.py", _VALUE_HOLDER)
            )
        assert code == 2
        assert "Resources: total" in capsys.readouterr().err

    @staticmethod
    def test_test_file_never_asks_jev(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        hook = PreEditDtoHook(
            checker=DtoMethodChecker(cache=CheckCache(connection=None))
        )
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ) as classify:
            code = hook.run(
                _write_payload(tmp_path / "tests" / "t.py", _VALUE_HOLDER)
            )
        assert code == 0
        classify.assert_not_called()

    @staticmethod
    def test_missing_key_fails_closed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
        hook = PreEditDtoHook(
            checker=DtoMethodChecker(cache=CheckCache(connection=None))
        )
        assert (
            hook.run(_write_payload(tmp_path / "m.py", _VALUE_HOLDER)) == 2
        )


class TestPreEditDtoHookPayload:
    @staticmethod
    def test_payload_that_is_not_a_tool_call_is_ignored(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        hook = PreEditDtoHook(
            checker=DtoMethodChecker(cache=CheckCache(connection=None))
        )
        assert hook.run("{not json") == 0
