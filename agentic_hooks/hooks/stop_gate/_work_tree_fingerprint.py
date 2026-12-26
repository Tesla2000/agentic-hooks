import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.hooks._command_runner import CommandRunner


class WorkTreeFingerprint(BaseModel):
    """A digest of a git work tree: HEAD, tracked changes and untracked files.

    Untracked directories are nested repositories and are digested the same way.
    None means the state cannot be read, for instance outside a git repository.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    runner: CommandRunner = Field(default_factory=CommandRunner)

    def compute(self, root: Path) -> str | None:
        parts = self._collect_digest_parts(root)
        if parts is None:
            return None
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()

    def _collect_digest_parts(self, root: Path) -> tuple[str, ...] | None:
        head = self._run_git(root, "rev-parse", "HEAD")
        changes = self._run_git(root, "diff", "HEAD", "--binary")
        untracked = self._run_git(root, "ls-files", "--others", "--exclude-standard")
        if head is None or changes is None or untracked is None:
            return None
        parts = [head, changes]
        for name in untracked.splitlines():
            digest = self._compute_entry_digest(root / name)
            if digest is None:
                return None
            parts.append(f"{name}:{digest}")
        return tuple(parts)

    def _compute_entry_digest(self, path: Path) -> str | None:
        if path.is_dir():
            nested = self._collect_digest_parts(path)
            return None if nested is None else "\0".join(nested)
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            return ""

    def _run_git(self, root: Path, *arguments: str) -> str | None:
        result = self.runner.run(("git", *arguments), cwd=root)
        if result is None or result.returncode != 0:
            return None
        return result.stdout
