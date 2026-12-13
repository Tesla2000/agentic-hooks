import pytest
from pydantic import BaseModel, Field

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._openai import OpenAIClassifier
from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from tests.chat_server import ChatServer
from tests.fakes import MemoryCache

_FILE = SourceFile(label="a.py", source="class A: ...")
_INSTRUCTION = "Is it a thing?"


class _Verdicts(BaseModel):
    described: Probability = Field(description="what a true means")
    bare: Probability


class _Provider(ModelProvider[_Verdicts]):
    def get_model(self) -> type[_Verdicts]:
        return _Verdicts


def _classifier(
    server: ChatServer, api_key: str | None = "secret"
) -> OpenAIClassifier[_Verdicts]:
    return OpenAIClassifier[_Verdicts](
        model_provider=_Provider(),
        cache=MemoryCache(model_provider=_Provider()),
        model="test-model",
        api_key=api_key,
        base_url=server.url,
    )


async def test_true_is_a_probability_of_one_and_false_of_zero(
    chat_server: ChatServer,
) -> None:
    chat_server.reply({"described": True, "bare": False})
    verdict = await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    assert verdict == _Verdicts(described=1.0, bare=0.0)


async def test_each_verdict_is_a_boolean_field_that_carries_its_description(
    chat_server: ChatServer,
) -> None:
    chat_server.reply({"described": False, "bare": False})
    await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    (request,) = chat_server.requests
    schema = request["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["described"] == {
        "type": "boolean",
        "description": "what a true means",
        "title": "Described",
    }
    assert schema["properties"]["bare"]["type"] == "boolean"
    assert set(schema["required"]) == {"described", "bare"}


async def test_the_instruction_is_the_system_message_and_the_source_the_user_one(
    chat_server: ChatServer,
) -> None:
    chat_server.reply({"described": False, "bare": False})
    await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    (request,) = chat_server.requests
    system, user = request["messages"]
    assert system["role"] == "system"
    assert system["content"].startswith(_INSTRUCTION)
    assert user == {"role": "user", "content": _FILE.source}
    assert request["model"] == "test-model"


async def test_the_api_key_is_sent(chat_server: ChatServer) -> None:
    chat_server.reply({"described": False, "bare": False})
    await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    assert chat_server.headers[0]["authorization"] == "Bearer secret"


async def test_the_key_comes_from_the_environment_when_not_given(
    chat_server: ChatServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "from-env")
    chat_server.reply({"described": False, "bare": False})
    await _classifier(chat_server, api_key=None).classify(_FILE, _INSTRUCTION)
    assert chat_server.headers[0]["authorization"] == "Bearer from-env"


async def test_a_missing_key_is_a_failure_not_an_exception(
    chat_server: ChatServer,
) -> None:
    result = await _classifier(chat_server, api_key=None).classify(_FILE, _INSTRUCTION)
    assert isinstance(result, ClassificationFailure)
    assert chat_server.requests == []


async def test_a_refusal_is_a_failure_with_its_text(chat_server: ChatServer) -> None:
    chat_server.reply(None, refusal="I cannot help with that")
    result = await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(reason="I cannot help with that")


async def test_an_empty_answer_is_a_failure(chat_server: ChatServer) -> None:
    chat_server.reply(None)
    result = await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    assert result == ClassificationFailure(reason="OpenAI gave no structured answer")


async def test_an_answer_that_is_not_the_schema_is_a_failure(
    chat_server: ChatServer,
) -> None:
    chat_server.content = "not json"
    result = await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    assert isinstance(result, ClassificationFailure)


async def test_a_server_error_is_a_failure(chat_server: ChatServer) -> None:
    chat_server.status = 400
    result = await _classifier(chat_server).classify(_FILE, _INSTRUCTION)
    assert isinstance(result, ClassificationFailure)
    assert "server said no" in result.reason


async def test_a_verdict_is_cached_and_not_asked_twice(chat_server: ChatServer) -> None:
    chat_server.reply({"described": True, "bare": True})
    classifier = _classifier(chat_server)
    await classifier.classify(_FILE, _INSTRUCTION)
    await classifier.classify(_FILE, _INSTRUCTION)
    assert len(chat_server.requests) == 1


async def test_requests_carry_a_prompt_cache_key_derived_from_the_instruction(
    chat_server: ChatServer,
) -> None:
    chat_server.reply({"described": False, "bare": False})
    classifier = _classifier(chat_server)
    await classifier.classify(_FILE, _INSTRUCTION)
    await classifier.classify(SourceFile(label="b.py", source="class B: ..."), "Other?")
    first, second = (request["prompt_cache_key"] for request in chat_server.requests)
    assert str(first).startswith("agentic-hooks-")
    assert first != second


async def test_the_same_instruction_gets_the_same_prompt_cache_key(
    chat_server: ChatServer,
) -> None:
    chat_server.reply({"described": False, "bare": False})
    classifier = _classifier(chat_server)
    await classifier.classify(_FILE, _INSTRUCTION)
    await classifier.classify(
        SourceFile(label="b.py", source="class B: ..."), _INSTRUCTION
    )
    first, second = (request["prompt_cache_key"] for request in chat_server.requests)
    assert first == second


async def test_a_given_prompt_cache_key_is_sent_as_it_is(
    chat_server: ChatServer,
) -> None:
    chat_server.reply({"described": False, "bare": False})
    classifier = _classifier(chat_server).model_copy(
        update={"prompt_cache_key": "mine"}
    )
    await classifier.classify(_FILE, _INSTRUCTION)
    (request,) = chat_server.requests
    assert request["prompt_cache_key"] == "mine"


async def test_prompt_caching_can_be_turned_off(chat_server: ChatServer) -> None:
    chat_server.reply({"described": False, "bare": False})
    classifier = _classifier(chat_server).model_copy(update={"prompt_cache": False})
    await classifier.classify(_FILE, _INSTRUCTION)
    (request,) = chat_server.requests
    assert "prompt_cache_key" not in request
