import json
from pathlib import Path
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.hooks._session_role import SessionRole


class _TitleEntry(BaseModel):
    """A ``custom-title`` line as Claude Code writes it to a transcript."""

    model_config = ConfigDict(frozen=True, extra="forbid", validate_by_name=True)

    type: Literal["custom-title"] = "custom-title"
    session_id: str = Field(alias="sessionId")
    custom_title: str = Field(alias="customTitle")


def _transcript(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "transcript.jsonl"
    path.write_text("\n".join(lines))
    return path


def _title(session_id: str, title: str) -> str:
    return _TitleEntry(session_id=session_id, custom_title=title).model_dump_json(
        by_alias=True
    )


@pytest.mark.parametrize(
    ("title", "role"),
    [
        ("implementation of x", SessionRole.IMPLEMENTATION),
        ("Implementation", SessionRole.IMPLEMENTATION),
        ("test-tdd for y", SessionRole.TEST_TDD),
        ("test the thing", SessionRole.TEST),
        ("something else", ""),
    ],
)
def test_role_comes_from_the_title_prefix(
    tmp_path: Path, title: str, role: str
) -> None:
    transcript = _transcript(tmp_path, _title("s1", title))
    assert SessionRole().find_role("s1", transcript) == role


def test_latest_title_of_the_session_wins(tmp_path: Path) -> None:
    transcript = _transcript(
        tmp_path, _title("s1", "test"), _title("s1", "implementation")
    )
    assert SessionRole().find_role("s1", transcript) == SessionRole.IMPLEMENTATION


def test_other_sessions_titles_are_ignored(tmp_path: Path) -> None:
    transcript = _transcript(tmp_path, _title("other", "implementation"))
    assert SessionRole().find_role("s1", transcript) == ""


def test_missing_transcript_has_no_role(tmp_path: Path) -> None:
    assert SessionRole().find_role("s1", tmp_path / "missing.jsonl") == ""


def test_malformed_lines_are_skipped(tmp_path: Path) -> None:
    transcript = _transcript(
        tmp_path,
        "custom-title but not json",
        json.dumps("custom-title as a bare string"),
        '{"type": "custom-title", "sessionId": "s1", "customTitle": 5}',
        _title("s1", "test"),
    )
    assert SessionRole().find_role("s1", transcript) == SessionRole.TEST


def test_untitled_entries_are_skipped(tmp_path: Path) -> None:
    transcript = _transcript(
        tmp_path, '{"type": "user", "note": "custom-title"}', _title("s1", "")
    )
    assert SessionRole().find_role("s1", transcript) == ""
