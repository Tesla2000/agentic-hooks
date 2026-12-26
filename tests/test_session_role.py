import json
from pathlib import Path

import pytest

from agentic_hooks.hooks._session_role import SessionRole


def _transcript(tmp_path: Path, *entries: object) -> Path:
    path = tmp_path / "transcript.jsonl"
    path.write_text("\n".join(json.dumps(entry) for entry in entries))
    return path


def _title(session_id: str, title: object) -> dict[str, object]:
    return {"type": "custom-title", "sessionId": session_id, "customTitle": title}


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
    path = tmp_path / "transcript.jsonl"
    path.write_text(
        "custom-title but not json\n"
        + json.dumps("custom-title as a bare string")
        + "\n"
        + json.dumps(_title("s1", 5))
        + "\n"
        + json.dumps(_title("s1", "test"))
    )
    assert SessionRole().find_role("s1", path) == SessionRole.TEST


def test_untitled_entries_are_skipped(tmp_path: Path) -> None:
    transcript = _transcript(
        tmp_path, {"type": "user", "note": "custom-title"}, _title("s1", "")
    )
    assert SessionRole().find_role("s1", transcript) == ""
