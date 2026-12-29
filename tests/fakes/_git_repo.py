import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class GitRepo(BaseModel):
    """Runs git in a project, with a committer identity for the tests."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def run(self, project: Path, *arguments: str) -> None:
        subprocess.run(
            ("git", "-c", "user.name=t", "-c", "user.email=t@t", *arguments),
            cwd=project,
            check=True,
            capture_output=True,
        )

    def make_changed_project(self, tmp_path: Path) -> Path:
        self.run(tmp_path, "init", "-q")
        (tmp_path / "a.py").write_text("x = 1\n")
        self.run(tmp_path, "add", ".")
        self.run(tmp_path, "commit", "-q", "-m", "base")
        (tmp_path / "a.py").write_text("x = 2\n")
        (tmp_path / "b.py").write_text("y = 1\n")
        (tmp_path / "broken.py").write_bytes(b"\xff\xfe")
        return tmp_path
