"""Stand-ins for the things hooks reach out to: commands and the classifier."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Self

import psycopg
from aiomysql import ProgrammingError
from pydantic import BaseModel, Field, PrivateAttr

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier.cache import Cache, CacheFailure
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks._executable_finder import ExecutableFinder

Responder = Callable[[tuple[str, ...]], CommandResult | None]


def ok(stdout: str = "", stderr: str = "") -> CommandResult:
    return CommandResult(returncode=0, stdout=stdout, stderr=stderr)


def failed(stdout: str = "", stderr: str = "") -> CommandResult:
    return CommandResult(returncode=1, stdout=stdout, stderr=stderr)


def nothing_collected(stdout: str = "no tests ran") -> CommandResult:
    return CommandResult(returncode=5, stdout=stdout, stderr="")


class ScriptedRunner(CommandRunner):
    """Answers each command with ``responder`` and remembers what it was asked."""

    responder: Responder = lambda command: ok()
    programs: frozenset[str] = frozenset({"uv"})
    _calls: list[tuple[tuple[str, ...], Path | None, float | None]] = PrivateAttr(
        default_factory=list
    )
    _inputs: list[bytes] = PrivateAttr(default_factory=list)

    @property
    def calls(self) -> list[tuple[tuple[str, ...], Path | None, float | None]]:
        return self._calls

    def run(
        self,
        command: tuple[str, ...],
        cwd: Path | None = None,
        timeout: float | None = None,
        stdin: bytes | None = None,
    ) -> CommandResult | None:
        self._calls.append((command, cwd, timeout))
        if stdin is not None:
            self._inputs.append(stdin)
        return self.responder(command)

    @property
    def inputs(self) -> list[bytes]:
        return self._inputs

    def is_available(self, program: str) -> bool:
        return program in self.programs


class FakeFinder(ExecutableFinder):
    """Finds the programs in ``programs`` in the first directory given."""

    programs: frozenset[str] = frozenset()

    def find(self, program: str, directories: Sequence[Path] = ()) -> Path | None:
        return directories[0] / program if program in self.programs else None


class FakeClassifier:
    """A ``ClassifierProtocol`` that answers every file with ``answer``.

    ``answer`` may be a verdict model, a ClassificationFailure, or a function
    from the file to either.
    """

    def __init__(
        self,
        answer: BaseModel
        | ClassificationFailure
        | Callable[[SourceFile], BaseModel | ClassificationFailure],
    ) -> None:
        self._answer = answer
        self.seen: list[SourceFile] = []
        self.instructions: list[str] = []

    async def classify(
        self, file: SourceFile, instruction: str
    ) -> BaseModel | ClassificationFailure:
        self.seen.append(file)
        self.instructions.append(instruction)
        return self._answer(file) if callable(self._answer) else self._answer

    async def classify_all(
        self, files: tuple[SourceFile, ...], instruction: str
    ) -> tuple[BaseModel, ...] | ClassificationFailure:
        results = [await self.classify(file, instruction) for file in files]
        for result in results:
            if isinstance(result, ClassificationFailure):
                return result
        return tuple(r for r in results if isinstance(r, BaseModel))


class MemoryCache[Value: BaseModel](Cache[Value]):
    """A cache in a dict of stored JSON, which can be told to fail."""

    values: dict[str, str] = Field(default_factory=dict)
    read_failure: CacheFailure | None = None
    write_failure: CacheFailure | None = None

    async def _read(self, file: SourceFile) -> str | None | CacheFailure:
        return self.read_failure or self.values.get(file.source)

    async def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        if self.write_failure is not None:
            return self.write_failure
        self.values[file.source] = stored
        return None


class MysqlCursor:
    def __init__(self, database: "MysqlDatabase") -> None:
        self._database = database
        self._row: tuple[str] | None = None
        self._found: list[tuple[str, str]] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def execute(self, sql: str, params: tuple[str, ...] = ()) -> None:
        self._database.executed.append((sql, params))
        if self._database.fail_on in sql:
            raise ProgrammingError(1064, "bad sql")
        if sql.startswith("SELECT"):
            value = self._database.rows.get(params[0])
            self._row = None if value is None else (value,)
        if sql.startswith("INSERT"):
            self._database.events.append(params)
            self._database.rows[params[0]] = params[1]

    async def fetchone(self) -> tuple[str] | None:
        return self._row


class MysqlConnection:
    def __init__(self, database: "MysqlDatabase") -> None:
        self._database = database

    def cursor(self) -> MysqlCursor:
        return MysqlCursor(self._database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        self._database.closed += 1

    def close(self) -> None:
        self._database.closed += 1


class MysqlDatabase:
    """A table of key to value that stands in for a MySQL server."""

    def __init__(self) -> None:
        self.rows: dict[str, str] = {}
        self.events: list[tuple[str, ...]] = []
        self.executed: list[tuple[str, tuple[str, ...]]] = []
        self.connects: list[dict[str, object]] = []
        self.closed = 0
        self.fail_on = "\0"
        self.refuse: Exception | None = None

    async def connect(self, **settings: object) -> MysqlConnection:
        self.connects.append(settings)
        if self.refuse is not None:
            raise self.refuse
        return MysqlConnection(self)


class PostgresCursor:
    def __init__(self, database: "PostgresDatabase") -> None:
        self._database = database
        self._row: tuple[str] | None = None
        self._found: list[tuple[str, str]] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def execute(self, sql: str | bytes, params: tuple[str, ...] = ()) -> None:
        text = sql.decode() if isinstance(sql, bytes) else sql
        if self._database.fail_on in text:
            raise self._database.error("bad sql")
        if text.startswith("SELECT") and "ANY" not in text:
            found = self._database.find_latest(params[0], params[1])
            self._row = None if found is None else (found,)
        elif text.startswith("SELECT"):
            self._found = [
                (key, value)
                for key in params[1]
                if (value := self._database.find_latest(params[0], key)) is not None
            ]
        if text.startswith("INSERT"):
            self._database.rows.append(params)

    async def fetchone(self) -> tuple[str] | None:
        return self._row

    async def fetchall(self) -> list[tuple[str, str]]:
        return self._found

    async def executemany(self, sql: str, params: list[tuple[str, str]]) -> None:
        for item in params:
            await self.execute(sql, item)


class PostgresConnection:
    def __init__(self, database: "PostgresDatabase") -> None:
        self._database = database

    def cursor(self) -> PostgresCursor:
        return PostgresCursor(self._database)

    async def close(self) -> None:
        self._database.closed += 1

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()


class PostgresDatabase:
    """An event table that stands in for a PostgreSQL server."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, ...]] = []
        self.urls: list[str] = []
        self.error: type[Exception] = psycopg.ProgrammingError
        self.closed = 0
        self.fail_on = "\0"
        self.refuse: Exception | None = None

    def find_latest(self, check: str, key: str) -> str | None:
        return next((r[-1] for r in reversed(self.rows) if r[:2] == (check, key)), None)

    async def connect(self, url: str, **settings: object) -> PostgresConnection:
        self.urls.append(url)
        if self.refuse is not None:
            raise self.refuse
        return PostgresConnection(self)
