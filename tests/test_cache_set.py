import json
import runpy
import sys
from pathlib import Path

import pytest
from pydantic import BaseModel

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache.mysql import MysqlCache, MysqlCacheSetCli
from agentic_hooks.classifier.cache.postgres import PostgresCache, PostgresCacheSetCli
from agentic_hooks.classifier.cache.sqlite import SqliteCache, SqliteCacheSetCli
from agentic_hooks.classifier.cache.sqlite._cache_connector import CacheConnector
from agentic_hooks.hooks.name_check import NameForm, NameFormProvider
from tests.fakes import read_one

_PROVIDER = "agentic_hooks.hooks.name_check.NameFormProvider"


def _cli(path: Path, verdict: str, source: str = "x") -> SqliteCacheSetCli:
    return SqliteCacheSetCli(
        model_provider=NameFormProvider,
        namespace="NameForm",
        source=source,
        verdict=verdict,
        connector=CacheConnector(path=path),
    )


async def _read_name(path: Path, name: str) -> BaseModel | None:
    cache = SqliteCache[BaseModel](
        model_provider=NameFormProvider(),
        namespace="NameForm",
        connector=CacheConnector(path=path),
    )
    return await read_one(cache, SourceFile(label="a.py", source=name))


async def test_a_set_verdict_is_what_the_check_reads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "c.sqlite3"
    await _cli(path, '{"verb": 0.4}', "max_level").cli_cmd()
    assert json.loads(capsys.readouterr().out) == {"verb": 0.4}
    assert await _read_name(path, "max_level") == NameForm(verb=0.4)


async def test_the_last_set_verdict_wins(tmp_path: Path) -> None:
    path = tmp_path / "c.sqlite3"
    await _cli(path, '{"verb": 0.1}').cli_cmd()
    await _cli(path, '{"verb": 0.9}').cli_cmd()
    assert await _read_name(path, "x") == NameForm(verb=0.9)


async def test_an_invalidated_verdict_is_a_miss_until_set_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "c.sqlite3"
    await _cli(path, '{"verb": 0.4}').cli_cmd()
    hide = _cli(path, "").model_copy(update={"invalidation": True})
    await hide.cli_cmd()
    assert capsys.readouterr().out.endswith("Invalidated\n")
    assert await _read_name(path, "x") is None
    await _cli(path, '{"verb": 0.9}').cli_cmd()
    assert await _read_name(path, "x") == NameForm(verb=0.9)


async def test_a_verdict_that_does_not_fit_the_model_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        await _cli(tmp_path / "c.sqlite3", '{"noun": 1}').cli_cmd()
    assert exit_info.value.code == 1
    assert capsys.readouterr().out.startswith("Failed")


async def test_an_unwritable_cache_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("")
    with pytest.raises(SystemExit) as exit_info:
        await _cli(blocked / "c.sqlite3", '{"verb": 1}').cli_cmd()
    assert exit_info.value.code == 1
    assert capsys.readouterr().out.startswith("Failed")


def test_every_kind_of_cache_builds_its_own_cache() -> None:
    sqlite = SqliteCacheSetCli(
        model_provider=NameFormProvider, namespace="NameForm", source="x", verdict="{}"
    )
    mysql = MysqlCacheSetCli(
        model_provider=NameFormProvider, namespace="NameForm", source="x", verdict="{}"
    )
    postgres = PostgresCacheSetCli(
        model_provider=NameFormProvider, namespace="NameForm", source="x", verdict="{}"
    )
    postgres_cache = postgres.create_cache()
    assert isinstance(sqlite.create_cache(), SqliteCache)
    assert isinstance(mysql.create_cache(), MysqlCache)
    assert isinstance(postgres_cache, PostgresCache)
    assert postgres_cache.namespace == "NameForm"


async def test_the_sqlite_module_runs_from_the_command_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "c.sqlite3"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "put_manually",
            "--model-provider",
            _PROVIDER,
            "--namespace",
            "NameForm",
            "--source",
            "x",
            "--verdict",
            '{"verb": 0.4}',
            "--connector.path",
            str(path),
        ],
    )
    runpy.run_module("agentic_hooks.classifier.cache.sqlite", run_name="__main__")
    assert json.loads(capsys.readouterr().out) == {"verb": 0.4}
    assert await _read_name(path, "x") == NameForm(verb=0.4)


@pytest.mark.parametrize("kind", ["mysql", "postgres"])
def test_a_database_that_cannot_be_reached_exits_one(
    kind: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "put_manually",
            "--model-provider",
            _PROVIDER,
            "--namespace",
            "NameForm",
            "--source",
            "x",
            "--verdict",
            '{"verb": 0.4}',
            "--connector.connect-timeout",
            "1",
        ],
    )
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module(f"agentic_hooks.classifier.cache.{kind}", run_name="__main__")
    assert exit_info.value.code == 1
    assert capsys.readouterr().out.startswith("Failed")


@pytest.mark.parametrize("kind", ["sqlite", "mysql", "postgres"])
def test_importing_the_module_does_not_run_it(kind: str) -> None:
    namespace = runpy.run_module(
        f"agentic_hooks.classifier.cache.{kind}.__main__",
        run_name="agentic_hooks.imported",
    )
    assert any(name.endswith("CacheSetCli") for name in namespace)
