import json
from pathlib import Path

from pydantic import ValidationError

from edit_payload.edit_preview import EditPreview
from edit_payload.hook_input import HookInput
from edit_payload.replacement import Replacement
from edit_payload.tool_input import ToolInput


class TestEditPreviewParse:
    @staticmethod
    def test_parses_tool_input_from_hook_payload() -> None:
        raw = json.dumps(
            {"tool_name": "Write", "tool_input": {"file_path": "/a.py"}}
        )
        payload = EditPreview.parse(raw)
        assert isinstance(payload, HookInput)
        assert payload.tool_input.file_path == "/a.py"

    @staticmethod
    def test_invalid_json_is_returned_as_value() -> None:
        assert isinstance(EditPreview.parse("{not json"), ValidationError)


class TestEditPreviewResultingSource:
    @staticmethod
    def test_write_content_is_the_resulting_source() -> None:
        tool = ToolInput(file_path="/nowhere.py", content="x = 1\n")
        assert EditPreview.resulting_source(tool) == "x = 1\n"

    @staticmethod
    def test_missing_file_without_content_is_empty(tmp_path: Path) -> None:
        tool = ToolInput(file_path=str(tmp_path / "missing.py"))
        assert EditPreview.resulting_source(tool) == ""

    @staticmethod
    def test_directory_path_is_empty(tmp_path: Path) -> None:
        tool = ToolInput(file_path=str(tmp_path))
        assert EditPreview.resulting_source(tool) == ""

    @staticmethod
    def test_single_edit_replaces_first_occurrence(tmp_path: Path) -> None:
        target = tmp_path / "a.py"
        target.write_text("a b a")
        tool = ToolInput(file_path=str(target), old_string="a", new_string="x")
        assert EditPreview.resulting_source(tool) == "x b a"

    @staticmethod
    def test_replace_all_replaces_every_occurrence(tmp_path: Path) -> None:
        target = tmp_path / "a.py"
        target.write_text("a b a")
        tool = ToolInput(
            file_path=str(target),
            old_string="a",
            new_string="x",
            replace_all=True,
        )
        assert EditPreview.resulting_source(tool) == "x b x"

    @staticmethod
    def test_multi_edit_applies_in_order(tmp_path: Path) -> None:
        target = tmp_path / "a.py"
        target.write_text("a")
        tool = ToolInput(
            file_path=str(target),
            edits=(
                Replacement(old_string="a", new_string="b"),
                Replacement(old_string="b", new_string="c"),
            ),
        )
        assert EditPreview.resulting_source(tool) == "c"

    @staticmethod
    def test_edit_that_does_not_match_gives_empty_source(
        tmp_path: Path,
    ) -> None:
        target = tmp_path / "a.py"
        target.write_text("a")
        tool = ToolInput(
            file_path=str(target), old_string="zzz", new_string="x"
        )
        assert EditPreview.resulting_source(tool) == ""

    @staticmethod
    def test_no_edit_fields_keep_the_file_text(tmp_path: Path) -> None:
        target = tmp_path / "a.py"
        target.write_text("unchanged")
        tool = ToolInput(file_path=str(target))
        assert EditPreview.resulting_source(tool) == "unchanged"


class TestEditPreviewUnreadableFile:
    @staticmethod
    def test_non_utf8_file_gives_empty_source(tmp_path: Path) -> None:
        target = tmp_path / "bin.py"
        target.write_bytes(b"\xff\xfe\x00")
        tool = ToolInput(file_path=str(target), old_string="a", new_string="b")
        assert EditPreview.resulting_source(tool) == ""
