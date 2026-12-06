from collections.abc import Callable

import litellm
from openai import OpenAIError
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


class LiteLLMClassifier[Verdicts: BaseModel](Classifier[Verdicts]):
    """Asks any model LiteLLM supports for a structured true or false per verdict.

    Every field of the verdict model is a question: its description says what
    counts as a true. True becomes a probability of 1 and false a probability
    of 0. ``model`` is a LiteLLM model name, such as ``openai/gpt-4o``.
    ``api_key`` and ``base_url`` fall back to the environment variables
    LiteLLM reads for that provider.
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
            response = await litellm.acompletion(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": f"{instruction}\nAnswer every field with true or false.",
                    },
                    {"role": "user", "content": file.source},
                ],
                response_format=answers,
                api_key=None
                if self.api_key is None
                else self.api_key.get_secret_value(),
                api_base=self.base_url,
                stream=False,
            )
            content = response.choices[0].message.content
            if content is None:
                return ClassificationFailure(reason="LiteLLM gave no answer")
            parsed = answers.model_validate_json(content)
            return verdicts.model_validate(
                {name: float(answer) for name, answer in parsed.model_dump().items()}
            )
        except (OpenAIError, ValidationError) as exc:
            return ClassificationFailure(reason=str(exc))
