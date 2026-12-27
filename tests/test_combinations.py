"""Every cache works with every classifier, picked by the hook's own config."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import NamedTuple, assert_never
from unittest.mock import AsyncMock

import pytest
from openai.resources import AsyncDecisions
from openai.types import Decision
from typesafe_sdk import AsyncTypeSafeClient, Noul, NoulAnswer, SystemOneResponse, Usage

from agentic_hooks import ClaudeExitCode
from agentic_hooks.classifier._classifier_type import ClassifierType
from agentic_hooks.classifier.cache._cache_type import CacheType
from agentic_hooks.hooks.factory import HookFactory
from tests import payloads
from tests.chat_server import ChatServer
from tests.fakes import MysqlDatabase, PostgresDatabase

_DTO_WITH_A_METHOD = "class Resources:\n    wood: int\n\n    def total(self) -> int:\n        return self.wood\n"
_SCORES = {
    "data": 1.0,
    "hints": 0.0,
    "redundant_check": 0.0,
    "incomplete_check": 0.0,
    "unbranded": 0.0,
    "narrowable": 0.0,
    "widenable": 0.0,
}


class _Setup(NamedTuple):
    """A config to put in the hook, and a way to see how much it was used."""

    config: dict[str, object]
    used: Callable[[], int]


def _jev_response(*, questions: dict[str, Noul], **_: object) -> SystemOneResponse:
    """Answers the questions a request asks, and no others."""
    return SystemOneResponse(
        model="jev",
        usage=Usage(),
        answers={
            name: NoulAnswer(type="noul", noul=_SCORES[name]) for name in questions
        },
    )


def _luna_decision(*, questions: list[dict[str, str]], **_: object) -> Decision:
    """Answers the predicates a request asks, and no others."""
    return Decision.model_validate(
        {
            "model": "gpt-6-luna",
            "answers": [
                {
                    "type": "predicate",
                    "name": question["name"],
                    "probability": _SCORES[question["name"]],
                }
                for question in questions
            ],
            "usage": {
                "input_tokens": 1,
                "input_tokens_details": {
                    "cache_write_tokens": 0,
                    "cached_tokens": 0,
                },
                "output_tokens": 0,
                "output_tokens_details": {"reasoning_tokens": 0},
                "total_tokens": 1,
            },
        }
    )


@pytest.fixture(params=list(ClassifierType), ids=lambda type_: type_.value)
def classifier(
    request: pytest.FixtureRequest,
    chat_server: ChatServer,
    monkeypatch: pytest.MonkeyPatch,
) -> _Setup:
    """A classifier whose service says every class is a data class."""
    type_: ClassifierType = request.param
    chat_server.reply({"data": True})
    match type_:
        case ClassifierType.JEV:
            asked = AsyncMock(side_effect=_jev_response)
            monkeypatch.setattr(AsyncTypeSafeClient, "system_one", asked)
            return _Setup({"type": "jev"}, lambda: asked.call_count)
        case ClassifierType.LUNA:
            asked = AsyncMock(side_effect=_luna_decision)
            monkeypatch.setattr(AsyncDecisions, AsyncDecisions.create.__name__, asked)
            config = {"type": "luna", "api_key": "key"}  # pragma: allowlist secret
            return _Setup(config, lambda: asked.call_count)
        case _:
            assert_never(type_)


@pytest.fixture(params=list(CacheType), ids=lambda type_: type_.value)
def cache(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    mysql_database: MysqlDatabase,
    postgres_database: PostgresDatabase,
) -> _Setup:
    """A cache whose storage can be counted."""
    type_: CacheType = request.param
    match type_:
        case CacheType.SQLITE:
            path = tmp_path / "cache.sqlite3"

            def stored() -> int:
                with closing(sqlite3.connect(path)) as connection:
                    row = connection.execute(
                        "SELECT COUNT(*) FROM verdict_events"
                    ).fetchone()
                return int(row[0])

            return _Setup({"type": "sqlite", "connector": {"path": str(path)}}, stored)
        case CacheType.MYSQL:
            config: dict[str, object] = {
                "type": "mysql",
                "connector": {"host": "db.example"},
            }
            return _Setup(config, lambda: len(mysql_database.events))
        case CacheType.POSTGRES:
            config = {
                "type": "postgres",
                "connector": {"url": "postgresql://db.invalid/cache"},
            }
            return _Setup(config, lambda: len(postgres_database.rows))
        case _:
            assert_never(type_)


async def test_any_cache_and_any_classifier_work_together(
    classifier: _Setup,
    cache: _Setup,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    hook = HookFactory().create_hook(
        {
            "type": "pre_edit_dto_hook",
            "classifier": classifier.config,
            "cache": cache.config,
        }
    )
    payload = payloads.write(tmp_path / "m.py", _DTO_WITH_A_METHOD)

    assert await hook.run(payload) == ClaudeExitCode.BLOCKING_ERROR
    assert "Resources" in capsys.readouterr().err
    assert (classifier.used(), cache.used()) == (2, 2)

    assert await hook.run(payload) == ClaudeExitCode.BLOCKING_ERROR
    assert (classifier.used(), cache.used()) == (2, 2)
