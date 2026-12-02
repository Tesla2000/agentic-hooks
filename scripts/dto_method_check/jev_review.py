# ruff: file-ignore[implicit-namespace-package]
from collections.abc import Mapping
from typing import ClassVar

from class_kind import ClassKind
from jev_failure import JevFailure
from pydantic import BaseModel, ConfigDict
from review_entry import ReviewEntry, ReviewKind
from typesafe_sdk import Choice, ChoiceAnswer, TypeSafeClient, TypeSafeError
from validator_verdict import ValidatorVerdict


class JevReview(BaseModel):
    """Answers every review question in one Jev call."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    MODEL: ClassVar[str] = "jev-1.13.0"
    # Bump when CRITERIA or the questions change so cached verdicts expire.
    REVISION: ClassVar[str] = "4"
    CRITERIA: ClassVar[dict[ReviewKind, dict[str, str]]] = {
        ReviewKind.dto: {
            ClassKind.data: (
                "A data class (DTO): a value holder whose main content is its "
                "fields, such as a model of a game entity, a resource amount, "
                "a record or a config. Its methods only read or derive values "
                "from its own fields. Test classes are never data classes."
            ),
            ClassKind.service: (
                "A service: a class whose main purpose is logic. Examples: "
                "state machines and queues that decide, schedule, complete or "
                "transition things, classes whose methods return changed "
                "copies of state, parsers, validators of outside input, "
                "coordinators, I/O, and test classes. Holding fields does not "
                "make a class data when its methods do the work. When unsure, "
                "it is a service."
            ),
        },
        ReviewKind.validator: {
            ValidatorVerdict.hints: (
                "The validator's rule can be stated by the field types alone: "
                "a Literal or union of allowed values, a narrower field type, "
                "an Annotated constraint such as Field(ge=...), or a separate "
                "subclass per case. Writing it as a type hint would make the "
                "validator unnecessary."
            ),
            ValidatorVerdict.runtime: (
                "The rule needs runtime logic that types cannot state: "
                "comparing the values of several fields, looking up data, "
                "arithmetic on values, or checking external state. When "
                "unsure, it is runtime."
            ),
        },
    }

    @classmethod
    def classify(
        cls, entries: tuple[ReviewEntry, ...]
    ) -> tuple[str | None, ...] | JevFailure:
        keys = tuple(f"item_{index}" for index in range(len(entries)))
        answers = cls._answers(keys, entries)
        if isinstance(answers, JevFailure):
            return answers
        return tuple(cls._answer(answers.get(key)) for key in keys)

    @classmethod
    def _answers(
        cls, keys: tuple[str, ...], entries: tuple[ReviewEntry, ...]
    ) -> Mapping[str, object] | JevFailure:
        try:
            with TypeSafeClient(model=cls.MODEL) as client:
                response = client.system_one(
                    state={
                        key: entry.source
                        for key, entry in zip(keys, entries, strict=True)
                    },
                    questions={
                        key: cls._question(key, entry)
                        for key, entry in zip(keys, entries, strict=True)
                    },
                )
        except TypeSafeError as exc:
            return JevFailure(reason=str(exc))
        return response.answers

    @classmethod
    def _question(cls, key: str, entry: ReviewEntry) -> Choice:
        return Choice(
            instructions=cls._instructions(key, entry),
            criteria=cls.CRITERIA[entry.kind],
        )

    @staticmethod
    def _instructions(key: str, entry: ReviewEntry) -> str:
        if entry.kind is ReviewKind.dto:
            return f"Is the Python class in `{key}` a data class or a service?"
        return (
            f"In the class in `{key}`, could the @model_validator method "
            f"`{entry.method}` be expressed as type hints on the fields?"
        )

    @staticmethod
    def _answer(answer: object) -> str | None:
        if isinstance(answer, ChoiceAnswer) and isinstance(answer.choice, str):
            return answer.choice
        return None
