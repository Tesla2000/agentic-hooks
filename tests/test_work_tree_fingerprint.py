from pathlib import Path

from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks.stop_gate._work_tree_fingerprint import WorkTreeFingerprint


def _git(root: Path, *arguments: str) -> None:
    result = CommandRunner().run(
        ("git", "-c", "user.name=t", "-c", "user.email=t@t", *arguments), cwd=root
    )
    assert result is not None
    assert result.returncode == 0, result.output


def _repository(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q")
    (root / "a.py").write_text("x = 1\n")
    _git(root, "add", "a.py")
    _git(root, "commit", "-q", "-m", "first")
    return root


def test_an_unchanged_tree_has_a_stable_fingerprint(tmp_path: Path) -> None:
    root = _repository(tmp_path / "repo")
    fingerprint = WorkTreeFingerprint()
    assert fingerprint.compute(root) == fingerprint.compute(root)


def test_editing_a_tracked_file_changes_it(tmp_path: Path) -> None:
    root = _repository(tmp_path / "repo")
    before = WorkTreeFingerprint().compute(root)
    (root / "a.py").write_text("x = 2\n")
    assert WorkTreeFingerprint().compute(root) != before


def test_editing_an_untracked_file_changes_it(tmp_path: Path) -> None:
    root = _repository(tmp_path / "repo")
    (root / "new.py").write_text("y = 1\n")
    before = WorkTreeFingerprint().compute(root)
    (root / "new.py").write_text("y = 2\n")
    assert WorkTreeFingerprint().compute(root) != before


def test_a_new_commit_changes_it(tmp_path: Path) -> None:
    root = _repository(tmp_path / "repo")
    before = WorkTreeFingerprint().compute(root)
    _git(root, "commit", "-q", "--allow-empty", "-m", "second")
    assert WorkTreeFingerprint().compute(root) != before


def test_editing_a_nested_repository_changes_it(tmp_path: Path) -> None:
    root = _repository(tmp_path / "repo")
    nested = _repository(root / "nested")
    before = WorkTreeFingerprint().compute(root)
    (nested / "a.py").write_text("x = 3\n")
    assert WorkTreeFingerprint().compute(root) != before


def test_a_directory_that_is_not_a_repository_has_none(tmp_path: Path) -> None:
    assert WorkTreeFingerprint().compute(tmp_path) is None


def test_a_nested_repository_without_commits_has_none(tmp_path: Path) -> None:
    root = _repository(tmp_path / "repo")
    (root / "empty").mkdir()
    _git(root / "empty", "init", "-q")
    assert WorkTreeFingerprint().compute(root) is None


def test_an_unreadable_untracked_file_still_has_a_fingerprint(
    tmp_path: Path,
) -> None:
    root = _repository(tmp_path / "repo")
    (root / "dangling").symlink_to(root / "missing")
    assert WorkTreeFingerprint().compute(root) is not None
