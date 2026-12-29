from typing import Literal
from unittest.mock import patch

import pytest
from openai import OpenAIError, omit
from openai.resources import AsyncDecisions
from openai.types import Decision
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._luna import LunaClassifier
from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from tests.fakes import MemoryCache

_FILE = SourceFile(label="a.py", source="class A: ...")
_INSTRUCTION = "Is it a thing?"
_USAGE = {
    "input_tokens": 10,
    "input_tokens_details": {"cache_write_tokens": 0, "cached_tokens": 0},
    "output_tokens": 0,
    "output_tokens_details": {"reasoning_tokens": 0},
    "total_tokens": 10,
}


class _Verdicts(BaseModel):
    described: Probability = Field(description="what a yes means")
    bare: Probability


class _Provider(ModelProvider[_Verdicts]):
    def get_model(self) -> type[_Verdicts]:
        return _Verdicts


class _Predicate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: Literal["predicate"] = "predicate"
    name: str
    probability: float


class _Refusal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: Literal["refusal"] = "refusal"
    name: str


class _Probability(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: str
    probability: float


class _Choice(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type: Literal["choice"] = "choice"
    name: str
    choice: str
    confidence: float
    probabilities: tuple[_Probability, ...]


type _Answer = _Predicate | _Refusal | _Choice


def _classifier(
    cache: MemoryCache | None = None,
    api_key: str | None = "secret",
    prompt_cache_key: str | None = None,
) -> LunaClassifier[_Verdicts]:
    return LunaClassifier[_Verdicts](
        model_provider=_Provider(),
        cache=cache or MemoryCache(model_provider=_Provider()),
        api_key=None if api_key is None else SecretStr(api_key),
        prompt_cache_key=prompt_cache_key,
    )


def _decision(answers: list[_Answer]) -> Decision:
    return Decision.model_validate(
        {
            "model": "gpt-6-luna",
            "answers": [answer.model_dump() for answer in answers],
            "usage": _USAGE,
        }
    )


async def test_each_verdict_is_a_predicate_question_named_after_it() -> None:
    decision = _decision(
        [
            _Predicate(name="described", probability=0.9),
            _Predicate(name="bare", probability=0.2),
        ]
    )
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ) as create:
        await _classifier().classify(_FILE, _INSTRUCTION)
    sent = create.call_args.kwargs
    assert sent["model"] == "gpt-6-luna"
    assert sent["input"] == _FILE.source
    assert sent["questions"] == [
        {
            "type": "predicate",
            "name": "described",
            "instructions": f"{_INSTRUCTION}\nVerdict: described\nTrue when: what a yes means",
        },
        {
            "type": "predicate",
            "name": "bare",
            "instructions": f"{_INSTRUCTION}\nVerdict: bare",
        },
    ]


async def test_each_probability_is_the_verdict() -> None:
    decision = _decision(
        [
            _Predicate(name="described", probability=0.9),
            _Predicate(name="bare", probability=0.2),
        ]
    )
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ):
        verdict = await _classifier().classify(_FILE, _INSTRUCTION)
    assert verdict == _Verdicts(described=0.9, bare=0.2)


async def test_answers_are_matched_by_name_not_by_position() -> None:
    decision = _decision(
        [
            _Predicate(name="bare", probability=0.2),
            _Predicate(name="described", probability=0.9),
        ]
    )
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ):
        verdict = await _classifier().classify(_FILE, _INSTRUCTION)
    assert verdict == _Verdicts(described=0.9, bare=0.2)


async def test_a_refusal_is_a_failure_naming_the_question() -> None:
    decision = _decision(
        [_Refusal(name="described"), _Predicate(name="bare", probability=0.2)]
    )
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(reason="Luna refused: described")


async def test_a_question_without_an_answer_is_a_failure() -> None:
    decision = _decision([_Predicate(name="described", probability=0.9)])
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(reason="Luna gave no answer for: bare")


async def test_an_answer_of_another_type_is_a_failure() -> None:
    choice = _Choice(
        name="described",
        choice="yes",
        confidence=0.9,
        probabilities=(
            _Probability(value="yes", probability=0.9),
            _Probability(value="no", probability=0.1),
        ),
    )
    decision = _decision([choice, _Predicate(name="bare", probability=0.2)])
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(
        reason="Luna answered described with a choice, not a predicate"
    )


async def test_a_probability_outside_zero_to_one_is_a_failure() -> None:
    decision = _decision(
        [
            _Predicate(name="described", probability=1.5),
            _Predicate(name="bare", probability=0.2),
        ]
    )
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert isinstance(result, ClassificationFailure)
    assert result.reason.startswith("probabilities do not match the verdicts")


async def test_an_openai_error_is_a_failure_not_an_exception() -> None:
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        side_effect=OpenAIError("service down"),
    ):
        result = await _classifier().classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(reason="service down")


async def test_a_missing_key_is_a_failure_and_no_request_is_sent() -> None:
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
    ) as create:
        result = await _classifier(api_key=None).classify(_FILE, _INSTRUCTION)
    assert isinstance(result, ClassificationFailure)
    create.assert_not_called()


async def test_the_prompt_cache_key_is_sent_when_set() -> None:
    decision = _decision(
        [
            _Predicate(name="described", probability=0.9),
            _Predicate(name="bare", probability=0.2),
        ]
    )
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ) as create:
        await _classifier(prompt_cache_key="shared").classify(_FILE, _INSTRUCTION)
    assert create.call_args.kwargs["prompt_cache_key"] == "shared"


async def test_the_prompt_cache_key_is_omitted_when_not_set() -> None:
    decision = _decision(
        [
            _Predicate(name="described", probability=0.9),
            _Predicate(name="bare", probability=0.2),
        ]
    )
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ) as create:
        await _classifier().classify(_FILE, _INSTRUCTION)
    assert create.call_args.kwargs["prompt_cache_key"] is omit


async def test_a_failure_is_not_cached() -> None:
    cache = MemoryCache(model_provider=_Provider())
    decision = _decision([_Predicate(name="described", probability=0.9)])
    with patch.object(
        AsyncDecisions,
        AsyncDecisions.create.__name__,
        autospec=True,
        return_value=decision,
    ):
        await _classifier(cache).classify(_FILE, _INSTRUCTION)
    assert cache.values == {}


def test_the_model_defaults_to_gpt_6_luna() -> None:
    assert _classifier().model == "gpt-6-luna"


def test_only_gpt_6_luna_is_accepted() -> None:
    provider = _Provider()
    with pytest.raises(ValidationError, match="gpt-6-luna"):
        LunaClassifier[_Verdicts].model_validate(
            {
                "model_provider": provider,
                "cache": MemoryCache(model_provider=provider),
                "model": "gpt-5.6-luna",
            }
        )
