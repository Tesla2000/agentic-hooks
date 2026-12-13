import hashlib
from collections.abc import Callable

from openai import AsyncOpenAI, OpenAIError, omit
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

    Requests send ``prompt_cache_key`` so OpenAI's own prompt cache reuses the
    shared instruction. Without ``prompt_cache_key`` it is derived from the
    instruction, so every question gets its own. Set ``prompt_cache`` to false
    for a server that rejects the parameter.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str
    api_key: SecretStr | None = None
    base_url: str | None = None
    prompt_cache: bool = True
    prompt_cache_key: str | None = None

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
                    prompt_cache_key=self._cache_key(instruction)
                    if self.prompt_cache
                    else omit,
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

    def _cache_key(self, instruction: str) -> str:
        if self.prompt_cache_key is not None:
            return self.prompt_cache_key
        return "agentic-hooks-" + hashlib.sha256(instruction.encode()).hexdigest()[:16]
