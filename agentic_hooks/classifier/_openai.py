from collections.abc import Callable

from openai import AsyncOpenAI, OpenAIError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    create_model,
)

from agentic_hooks.classifier._classification_failure import ClassificationFailure
from agentic_hooks.classifier._classifier import Classifier
from agentic_hooks.classifier._source_file import SourceFile

_create_model: Callable[..., type[BaseModel]] = create_model


class OpenAIClassifier[Verdicts: BaseModel](Classifier[Verdicts]):
    """Asks an OpenAI model for a structured true or false per verdict.

    Every field of the verdict model is a question: its description says what
    counts as a true. True becomes a probability of 1 and false a probability
    of 0. ``api_key`` falls back to the ``OPENAI_API_KEY`` environment
    variable, and ``base_url`` points the client at any OpenAI-compatible server.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str
    api_key: SecretStr | None = None
    base_url: str | None = None

    async def _ask(
        self, file: SourceFile, instruction: str
    ) -> Verdicts | ClassificationFailure:
        verdicts = self.model_provider.get_model()
        answers = _create_model(
            "Answers",
            **{
                name: (bool, Field(description=field.description))
                for name, field in verdicts.model_fields.items()
            },
        )
        try:
            async with AsyncOpenAI(
                api_key=None
                if self.api_key is None
                else self.api_key.get_secret_value(),
                base_url=self.base_url,
            ) as client:
                completion = await client.chat.completions.parse(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": f"{instruction}\nAnswer every field with true or false.",
                        },
                        {"role": "user", "content": file.source},
                    ],
                    response_format=answers,
                )
            message = completion.choices[0].message
            if message.parsed is None:
                return ClassificationFailure(
                    reason=message.refusal or "OpenAI gave no structured answer"
                )
            return verdicts.model_validate(
                {
                    name: float(answer)
                    for name, answer in message.parsed.model_dump().items()
                }
            )
        except (OpenAIError, ValidationError) as exc:
            return ClassificationFailure(reason=str(exc))
