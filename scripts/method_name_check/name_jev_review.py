# ruff: file-ignore[implicit-namespace-package]
from collections.abc import Mapping
from typing import ClassVar

from jev_failure import JevFailure
from jev_review import JevReview
from name_entry import NameEntry
from name_kind import NameKind
from name_verdict import NameVerdict
from pydantic import BaseModel, ConfigDict
from typesafe_sdk import Choice, ChoiceAnswer, TypeSafeClient, TypeSafeError


class NameJevReview(BaseModel):
    """Answers one verdict per name in a single Jev call, from names only."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    MODEL: ClassVar[str] = JevReview.MODEL
    # Bump when CRITERIA or the instructions change so cached verdicts expire.
    REVISION: ClassVar[str] = "1"
    CRITERIA: ClassVar[dict[NameKind, dict[str, str]]] = {
        NameKind.method: {
            NameVerdict.sound: (
                "The name starts with a verb in the imperative form followed "
                "by what it acts on, such as get_x, build_x, add_x, "
                "complete_x, or a predicate such as is_x, has_x, can_x, or a "
                "conversion such as to_x, from_x, and it uses the same verb "
                "pattern as the other method names of the class. Names such "
                "as perform and can_be_performed are sound. When unsure, it "
                "is sound."
            ),
            NameVerdict.not_verb: (
                "The name does not start with a verb: it is a bare noun, a "
                "noun phrase, an adjective or a participle, such as total, "
                "result, village_list or queued_buildings."
            ),
            NameVerdict.breaks_pattern: (
                "The name starts with a verb but disagrees with the pattern "
                "its sibling methods establish: a different verb for the same "
                "kind of operation (fetch_x next to get_y, retrieve_x next "
                "to get_y), a different word order, or a form such as a gerund "
                "or third person (gets_x, getting_x) where the siblings use "
                "the imperative."
            ),
        },
        NameKind.attribute: {
            NameVerdict.sound: (
                "The name is a noun or noun phrase that describes a value, "
                "such as level, resource_amount, queued_buildings. A boolean "
                "attribute named is_x, has_x or by an adjective such as "
                "enabled is sound. When unsure, it is sound."
            ),
            NameVerdict.not_noun: (
                "The name is a verb or an action, such as get_total, run, "
                "build or compute_cost, so it reads like a method rather "
                "than a value."
            ),
        },
    }
    INSTRUCTIONS: ClassVar[dict[NameKind, str]] = {
        NameKind.method: (
            "`{key}` describes a method name of a Python class and the "
            "other method names in that class. Is the method name verb-based "
            "and consistent with the other method names?"
        ),
        NameKind.attribute: (
            "`{key}` describes a field or property name of a Python class. "
            "Is the name noun-based?"
        ),
    }

    @classmethod
    def classify(
        cls, entries: tuple[NameEntry, ...]
    ) -> tuple[str | None, ...] | JevFailure:
        keys = tuple(f"item_{index}" for index in range(len(entries)))
        answers = cls._answers(keys, entries)
        if isinstance(answers, JevFailure):
            return answers
        return tuple(cls._answer(answers.get(key)) for key in keys)

    @classmethod
    def _answers(
        cls, keys: tuple[str, ...], entries: tuple[NameEntry, ...]
    ) -> Mapping[str, object] | JevFailure:
        try:
            with TypeSafeClient(model=cls.MODEL) as client:
                response = client.system_one(
                    state={
                        key: entry.description
                        for key, entry in zip(keys, entries, strict=True)
                    },
                    questions={
                        key: Choice(
                            instructions=cls.INSTRUCTIONS[entry.kind].format(
                                key=key
                            ),
                            criteria=cls.CRITERIA[entry.kind],
                        )
                        for key, entry in zip(keys, entries, strict=True)
                    },
                )
        except TypeSafeError as exc:
            return JevFailure(reason=str(exc))
        return response.answers

    @staticmethod
    def _answer(answer: object) -> str | None:
        if isinstance(answer, ChoiceAnswer) and isinstance(answer.choice, str):
            return answer.choice
        return None
