from typing import Literal

from openai import AsyncOpenAI, OpenAIError, omit
from openai.types import Decision
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from agentic_hooks.classifier._classification_failure import ClassificationFailure
from agentic_hooks.classifier._classifier import Classifier
from agentic_hooks.classifier._classifier_type import ClassifierType
from agentic_hooks.classifier._source_file import SourceFile


class _PredicateQuestion(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: Literal["predicate"] = "predicate"
    name: str
    instructions: str


class LunaClassifier[Verdicts: BaseModel](Classifier[Verdicts]):
    """Asks OpenAI's Decisions API one predicate per verdict about one source file.

    Every field of the verdict model is a predicate question named after the
    field. The answer is that verdict's probability from 0 to 1, read from the
    answer with the same ``name``. A refusal, a missing answer or an answer of
    another type is a failure, so the hook fails closed.

    ``api_key`` falls back to ``OPENAI_API_KEY`` and ``base_url`` to
    ``OPENAI_BASE_URL``, as the OpenAI client does. ``prompt_cache_key`` is sent
    only when set.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[ClassifierType.LUNA] = Field(
        default=ClassifierType.LUNA, alias="type"
    )
    model: Literal["gpt-6-luna"] = "gpt-6-luna"
    api_key: SecretStr | None = None
    base_url: str | None = None
    prompt_cache_key: str | None = None

    async def _ask(
        self, file: SourceFile, instruction: str
    ) -> Verdicts | ClassificationFailure:
        verdicts = self.model_provider.get_model()
        questions = self._build_questions(verdicts, instruction)
        try:
            async with AsyncOpenAI(
                api_key=None
                if self.api_key is None
                else self.api_key.get_secret_value(),
                base_url=self.base_url,
            ) as client:
                decision = await client.decisions.create(
                    model=self.model,
                    input=file.source,
                    questions=[
                        {
                            "type": "predicate",
                            "name": question.name,
                            "instructions": question.instructions,
                        }
                        for question in questions
                    ],
                    prompt_cache_key=omit
                    if self.prompt_cache_key is None
                    else self.prompt_cache_key,
                )
        except OpenAIError as exc:
            return ClassificationFailure(reason=str(exc))
        return self._read_verdict(verdicts, decision)

    def _build_questions(
        self, verdicts: type[Verdicts], instruction: str
    ) -> tuple[_PredicateQuestion, ...]:
        return tuple(
            self._build_question(name, field.description, instruction)
            for name, field in verdicts.model_fields.items()
        )

    def _build_question(
        self, name: str, description: str | None, instruction: str
    ) -> _PredicateQuestion:
        text = f"{instruction}\nVerdict: {name}"
        if description is not None:
            text += f"\nTrue when: {description}"
        return _PredicateQuestion(name=name, instructions=text)

    def _read_verdict(
        self, verdicts: type[Verdicts], decision: Decision
    ) -> Verdicts | ClassificationFailure:
        answers = {answer.name: answer for answer in decision.answers}
        probabilities: dict[str, float] = {}
        for name in verdicts.model_fields:
            answer = answers.get(name)
            if answer is None:
                return ClassificationFailure(reason=f"Luna gave no answer for: {name}")
            if answer.type == "refusal":
                return ClassificationFailure(reason=f"Luna refused: {name}")
            if answer.type != "predicate":
                return ClassificationFailure(
                    reason=f"Luna answered {name} with a {answer.type}, not a predicate"
                )
            probabilities[name] = answer.probability
        try:
            return verdicts.model_validate(probabilities)
        except ValidationError as exc:
            return ClassificationFailure(
                reason=f"probabilities do not match the verdicts: {exc}"
            )
