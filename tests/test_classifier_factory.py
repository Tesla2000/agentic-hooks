import pytest
from pydantic import BaseModel, ValidationError

from agentic_hooks.classifier import _classifier_type
from agentic_hooks.classifier._classifier_type import ClassifierType
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier._litellm import LiteLLMClassifier
from agentic_hooks.classifier._openai import OpenAIClassifier
from agentic_hooks.classifier.factory import ClassifierFactory
from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from tests.fakes import MemoryCache


class _Verdicts(BaseModel):
    yes: Probability


class _Provider(ModelProvider[_Verdicts]):
    def get_model(self) -> type[_Verdicts]:
        return _Verdicts


def _create(config: dict[str, object]) -> BaseModel:
    provider = _Provider()
    return ClassifierFactory().create_classifier(
        {
            **config,
            "model_provider": provider,
            "cache": MemoryCache(model_provider=provider),
        }
    )


def _without(monkeypatch: pytest.MonkeyPatch, package: str) -> None:
    """Makes ``package`` look like it is not installed."""
    monkeypatch.setattr(
        _classifier_type,
        "find_spec",
        lambda name: None if name == package else object(),
    )


def test_jev_needs_no_arguments() -> None:
    classifier = _create({"type": "jev"})
    assert isinstance(classifier, JevClassifier)
    assert classifier.model == "jev-1.13.0"


def test_jev_takes_a_model() -> None:
    classifier = _create({"type": "jev", "model": "jev-latest"})
    assert isinstance(classifier, JevClassifier)
    assert classifier.model == "jev-latest"


def test_openai_takes_its_arguments_from_the_config() -> None:
    classifier = _create(
        {
            "type": "openai",
            "model": "gpt-x",
            "api_key": "secret",  # pragma: allowlist secret
            "base_url": "http://llm/v1",
        }
    )
    assert isinstance(classifier, OpenAIClassifier)
    assert classifier.model == "gpt-x"
    assert classifier.api_key is not None
    assert classifier.api_key.get_secret_value() == "secret"
    assert classifier.base_url == "http://llm/v1"


def test_litellm_takes_its_arguments_from_the_config() -> None:
    classifier = _create(
        {
            "type": "litellm",
            "model": "openai/gpt-x",
            "api_key": "secret",  # pragma: allowlist secret
            "base_url": "http://llm",
        }
    )
    assert isinstance(classifier, LiteLLMClassifier)
    assert classifier.model == "openai/gpt-x"
    assert classifier.api_key is not None
    assert classifier.api_key.get_secret_value() == "secret"
    assert classifier.base_url == "http://llm"


@pytest.mark.parametrize("type_", ["openai", "litellm"])
def test_a_classifier_that_needs_a_model_says_so(type_: str) -> None:
    with pytest.raises(ValidationError, match="model"):
        _create({"type": type_})


def test_an_argument_the_classifier_does_not_have_is_rejected() -> None:
    with pytest.raises(ValidationError, match="api_key"):
        _create({"type": "jev", "api_key": "secret"})  # pragma: allowlist secret


def test_a_config_without_a_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="type is required"):
        _create({})


def test_an_unknown_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="gemini"):
        _create({"type": "gemini"})


def test_the_classifier_keeps_the_provider_and_the_cache_it_was_given() -> None:
    provider = _Provider()
    cache = MemoryCache(model_provider=provider)
    classifier = ClassifierFactory().create_classifier(
        {"type": "jev", "model_provider": provider, "cache": cache}
    )
    assert classifier.model_provider is provider
    assert classifier.cache is cache


def test_every_installed_classifier_is_available() -> None:
    assert ClassifierType.installed() == (
        ClassifierType.JEV,
        ClassifierType.OPENAI,
        ClassifierType.LITELLM,
    )


def test_a_classifier_whose_package_is_missing_is_not_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without(monkeypatch, "litellm")
    assert ClassifierType.installed() == (ClassifierType.JEV, ClassifierType.OPENAI)


def test_asking_for_a_classifier_whose_package_is_missing_lists_what_can_be_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without(monkeypatch, "litellm")
    with pytest.raises(
        ValueError, match="litellm needs the litellm package.*jev, openai"
    ):
        _create({"type": "litellm", "model": "openai/gpt-x"})


def test_a_missing_package_does_not_stop_the_other_classifiers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without(monkeypatch, "litellm")
    assert isinstance(_create({"type": "openai", "model": "gpt-x"}), OpenAIClassifier)


def test_the_factory_is_generic_around_the_model_type() -> None:
    provider = _Provider()
    classifier = ClassifierFactory[_Verdicts]().create_classifier(
        {
            "type": "jev",
            "model_provider": provider,
            "cache": MemoryCache(model_provider=provider),
        }
    )
    assert isinstance(classifier, JevClassifier)
