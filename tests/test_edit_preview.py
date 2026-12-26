from pathlib import Path

import pytest

from agentic_hooks.hooks._edit_preview import EditPreview
from tests import payloads

_SOURCE = "a = 1\na = 1\n"


def test_path_of_a_write() -> None:
    assert EditPreview(payload=payloads.write("/p/a.py", "")).path == Path("/p/a.py")


def test_path_of_a_notebook() -> None:
    assert EditPreview(payload=payloads.notebook_edit("/p/a.ipynb")).path == Path(
        "/p/a.ipynb"
    )


def test_write_replaces_everything() -> None:
    preview = EditPreview(payload=payloads.write("a.py", "new"))
    assert preview.build_resulting_source(None) == "new"
    assert preview.build_resulting_source("old") == "new"


def test_edit_replaces_the_first_match() -> None:
    preview = EditPreview(payload=payloads.edit("a.py", "a = 1", "a = 2"))
    assert preview.build_resulting_source(_SOURCE) == "a = 2\na = 1\n"


def test_edit_can_replace_every_match() -> None:
    preview = EditPreview(payload=payloads.edit("a.py", "a = 1", "a = 2", True))
    assert preview.build_resulting_source(_SOURCE) == "a = 2\na = 2\n"


def test_multi_edit_applies_the_edits_in_order() -> None:
    preview = EditPreview(
        payload=payloads.multi_edit(
            "a.py", (("a = 1", "b = 1", False), ("b = 1", "c = 1", False))
        )
    )
    assert preview.build_resulting_source(_SOURCE) == "c = 1\na = 1\n"


@pytest.mark.parametrize("current", [None, "unrelated"])
def test_edit_that_cannot_apply_leaves_nothing(current: str | None) -> None:
    preview = EditPreview(payload=payloads.edit("a.py", "a = 1", "a = 2"))
    assert preview.build_resulting_source(current) == ""


def test_multi_edit_with_one_failing_edit_leaves_nothing() -> None:
    preview = EditPreview(
        payload=payloads.multi_edit(
            "a.py", (("a = 1", "b = 1", False), ("missing", "x", False))
        )
    )
    assert preview.build_resulting_source(_SOURCE) == ""


def test_notebooks_are_not_python_source() -> None:
    preview = EditPreview(payload=payloads.notebook_edit("a.ipynb"))
    assert preview.build_resulting_source("{}") == ""
    assert preview.build_resulting_source(None) == ""
