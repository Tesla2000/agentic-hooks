# ruff: file-ignore[implicit-namespace-package]

from collections.abc import Mapping
from typing import ClassVar

from class_kind import ClassKind
from jev_failure import JevFailure
from pydantic import BaseModel, ConfigDict
from typesafe_sdk import Choice, ChoiceAnswer, TypeSafeClient, TypeSafeError


class JevClassifier(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    MODEL: ClassVar[str] = "jev-1.13.0"
    # Bump when CRITERIA change so cached verdicts from older wording expire.
    REVISION: ClassVar[str] = "2"
    CRITERIA: ClassVar[dict[str, str]] = {
        ClassKind.data: (
            "A data class (DTO): a value holder whose main content is its "
            "fields, such as a model of a game entity, a resource amount, "
            "a record or a config. Helper methods on its own values are "
            "incidental. Test classes are never data classes."
        ),
        ClassKind.service: (
            "A service: a class whose main content is its behaviour. "
            "Examples: test classes and test suites, parsers, validators of "
            "outside input, coordinators, I/O, and any class whose methods "
            "perform actions or checks. When unsure, it is a service."
        ),
    }

    @classmethod
    def classify(
        cls, sources: tuple[str, ...]
    ) -> tuple[ClassKind, ...] | JevFailure:
        keys = tuple(f"class_{index}" for index in range(len(sources)))
        answers = cls._answers(keys, sources)
        if isinstance(answers, JevFailure):
            return answers
        return cls._resolved(
            keys, tuple(cls._kind(answers.get(key)) for key in keys)
        )

    @classmethod
    def _answers(
        cls, keys: tuple[str, ...], sources: tuple[str, ...]
    ) -> Mapping[str, object] | JevFailure:
        try:
            with TypeSafeClient(model=cls.MODEL) as client:
                response = client.system_one(
                    state=dict(zip(keys, sources, strict=True)),
                    questions={key: cls._question(key) for key in keys},
                )
        except TypeSafeError as exc:
            return JevFailure(reason=str(exc))
        return response.answers

    @staticmethod
    def _resolved(
        keys: tuple[str, ...], kinds: tuple[ClassKind | None, ...]
    ) -> tuple[ClassKind, ...] | JevFailure:
        missing = tuple(
            key for key, kind in zip(keys, kinds, strict=True) if kind is None
        )
        if missing:
            return JevFailure(
                reason=f"no valid data/service answer for {', '.join(missing)}"
            )
        return tuple(kind for kind in kinds if kind is not None)

    @classmethod
    def _question(cls, key: str) -> Choice:
        return Choice(
            instructions=(
                f"Is the Python class in `{key}` a data class or a service?"
            ),
            criteria=cls.CRITERIA,
        )

    @staticmethod
    def _kind(answer: object) -> ClassKind | None:
        if isinstance(answer, ChoiceAnswer) and answer.choice in ClassKind:
            return ClassKind(answer.choice)
        return None
