# ruff: file-ignore[implicit-namespace-package]
from collections.abc import Mapping
from typing import ClassVar

from action_report import ActionReport
from action_verdict import ActionVerdict
from jev_failure import JevFailure
from jev_review import JevReview
from pydantic import BaseModel, ConfigDict
from typesafe_sdk import Choice, ChoiceAnswer, TypeSafeClient, TypeSafeError


class BrandedJevReview(BaseModel):
    """Answers one verdict per action class in a single Jev call."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    MODEL: ClassVar[str] = JevReview.MODEL
    # Bump when CRITERIA or the question changes so cached verdicts expire.
    REVISION: ClassVar[str] = "3"
    CRITERIA: ClassVar[dict[str, str]] = {
        ActionVerdict.sound: (
            "can_be_performed checks every condition perform depends on and "
            "narrows to a private brand type, and perform runs straight "
            "through: no early return of the unchanged input, no None or "
            "bounds branch, no fallback for a state the check rejects. An "
            "action with no precondition whose check always returns True "
            "also counts as sound."
        ),
        ActionVerdict.redundant_check: (
            "perform validates again or has a fallback branch, such as "
            "returning the input unchanged, handling None, a missing index "
            "or an unaffordable state, for a situation can_be_performed "
            "already rejects."
        ),
        ActionVerdict.incomplete_check: (
            "perform relies on something can_be_performed does not check: "
            "an index, lookup or .index() call that can miss, a value that "
            "can be absent, or stock, time or queue room that is never "
            "compared."
        ),
        ActionVerdict.unbranded: (
            "can_be_performed does real validation but narrows to a plain "
            "input type instead of a private brand type, so the input of "
            "perform is not proven to be validated."
        ),
    }
    INSTRUCTIONS: ClassVar[str] = (
        "The Python action class in `{key}` has a can_be_performed check "
        "that narrows its input with a TypeGuard, and a perform method "
        "that takes the narrowed input. Which verdict describes how perform "
        "relies on the check? If several apply, prefer incomplete_check, then "
        "redundant_check, then unbranded. When unsure, it is sound."
    )

    @classmethod
    def classify(
        cls, entries: tuple[ActionReport, ...]
    ) -> tuple[str | None, ...] | JevFailure:
        keys = tuple(f"item_{index}" for index in range(len(entries)))
        answers = cls._answers(keys, entries)
        if isinstance(answers, JevFailure):
            return answers
        return tuple(cls._answer(answers.get(key)) for key in keys)

    @classmethod
    def _answers(
        cls, keys: tuple[str, ...], entries: tuple[ActionReport, ...]
    ) -> Mapping[str, object] | JevFailure:
        try:
            with TypeSafeClient(model=cls.MODEL) as client:
                response = client.system_one(
                    state={
                        key: entry.source
                        for key, entry in zip(keys, entries, strict=True)
                    },
                    questions={
                        key: Choice(
                            instructions=cls.INSTRUCTIONS.format(key=key),
                            criteria=cls.CRITERIA,
                        )
                        for key in keys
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
