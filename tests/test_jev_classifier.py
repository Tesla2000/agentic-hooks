from collections.abc import Mapping
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import BaseModel, Field
from typesafe_sdk import (
    AsyncTypeSafeClient,
    Noul,
    NoulAnswer,
    SystemOneResponse,
    TypeSafeError,
    Usage,
)

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from tests.fakes import MemoryCache

_FILE = SourceFile(label="a.py", source="class A: ...")
_INSTRUCTION = "Is it a thing?"


class _Verdicts(BaseModel):
    described: Probability = Field(description="what a yes means")
    bare: Probability


class _Provider(ModelProvider[_Verdicts]):
    def get_model(self) -> type[_Verdicts]:
        return _Verdicts


def _response(scores: Mapping[str, float]) -> SystemOneResponse:
    return SystemOneResponse(
        model="jev",
        usage=Usage(),
        answers={
            name: NoulAnswer(type="noul", noul=score) for name, score in scores.items()
        },
    )


def _classifier(cache: MemoryCache | None = None) -> JevClassifier[_Verdicts]:
    return JevClassifier[_Verdicts](
        model_provider=_Provider(),
        cache=cache or MemoryCache(model_provider=_Provider()),
    )


def _jev(**kwargs: object) -> AsyncMock:
    return AsyncMock(**kwargs)


async def test_each_verdict_is_asked_as_its_own_yes_no_question() -> None:
    jev = _jev(return_value=_response({"described": 0.9, "bare": 0.2}))
    with patch.object(AsyncTypeSafeClient, "system_one", jev):
        verdict = await _classifier().classify(_FILE, _INSTRUCTION)
    assert verdict == _Verdicts(described=0.9, bare=0.2)
    sent = jev.call_args.kwargs
    assert sent["state"] == {"file": _FILE.source}
    assert sent["questions"] == {
        "described": Noul(
            instructions=_INSTRUCTION, criteria={"true": "what a yes means"}
        ),
        "bare": Noul(instructions=_INSTRUCTION, criteria=None),
    }


async def test_scores_are_independent_and_need_not_sum_to_one() -> None:
    jev = _jev(return_value=_response({"described": 0.9, "bare": 0.8}))
    with patch.object(AsyncTypeSafeClient, "system_one", jev):
        verdict = await _classifier().classify(_FILE, _INSTRUCTION)
    assert verdict == _Verdicts(described=0.9, bare=0.8)


async def test_requests_share_one_client() -> None:
    jev = _jev(return_value=_response({"described": 0.9, "bare": 0.2}))
    classifier = _classifier()
    with (
        patch.object(AsyncTypeSafeClient, "__init__", return_value=None) as init,
        patch.object(AsyncTypeSafeClient, "system_one", jev),
    ):
        await classifier.classify(SourceFile(label="a.py", source="one"), _INSTRUCTION)
        await classifier.classify(SourceFile(label="b.py", source="two"), _INSTRUCTION)
    assert jev.await_count == 2
    assert init.call_count == 1


async def test_a_jev_error_is_a_failure() -> None:
    jev = _jev(side_effect=TypeSafeError("service down"))
    with patch.object(AsyncTypeSafeClient, "system_one", jev):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(reason="service down")


async def test_a_missing_api_key_is_a_failure_not_an_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY")
    result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert isinstance(result, ClassificationFailure)


async def test_a_question_jev_did_not_answer_is_a_failure() -> None:
    jev = _jev(return_value=_response({"described": 0.5}))
    with patch.object(AsyncTypeSafeClient, "system_one", jev):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(reason="Jev gave no answer for: bare")


async def test_a_probability_outside_zero_to_one_is_a_failure() -> None:
    jev = _jev(return_value=_response({"described": 1.5, "bare": 0.5}))
    with patch.object(AsyncTypeSafeClient, "system_one", jev):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert isinstance(result, ClassificationFailure)
    assert result.reason.startswith("probabilities do not match the verdicts")


async def test_a_failure_is_not_cached() -> None:
    cache = MemoryCache(model_provider=_Provider())
    jev = _jev(return_value=_response({"described": 1.5, "bare": 0.5}))
    with patch.object(AsyncTypeSafeClient, "system_one", jev):
        await _classifier(cache).classify(_FILE, _INSTRUCTION)
    assert cache.values == {}


def test_the_model_is_configurable() -> None:
    assert _classifier().model == "jev-1.13.0"
    other = JevClassifier[_Verdicts](
        model_provider=_Provider(),
        cache=MemoryCache(model_provider=_Provider()),
        model="jev-latest",
    )
    assert other.model == "jev-latest"
