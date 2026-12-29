from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError
from typesafe_sdk import (
    AsyncTypeSafeClient,
    Noul,
    SystemOneResponse,
    TypeSafeError,
)

from agentic_hooks.classifier._classification_failure import ClassificationFailure
from agentic_hooks.classifier._classifier_type import ClassifierType
from agentic_hooks.classifier._source_file import SourceFile

from ._classifier import Classifier


class JevClassifier[Verdicts: BaseModel](Classifier[Verdicts]):
    """Asks Jev one yes/no question per verdict about one source file.

    Every field of the verdict model is a question: its description says what
    counts as a yes, and its answer is that verdict's own probability from 0 to
    1. The probabilities are independent, so they do not have to sum to 1.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[ClassifierType.JEV] = Field(default=ClassifierType.JEV, alias="type")
    model: str = "jev-1.13.0"
    _client: AsyncTypeSafeClient | None = PrivateAttr(default=None)

    async def _ask(
        self, file: SourceFile, instruction: str
    ) -> Verdicts | ClassificationFailure:
        response = await self._send_request(file, instruction)
        if isinstance(response, ClassificationFailure):
            return response
        return self._read_verdict(response)

    async def _send_request(
        self, file: SourceFile, instruction: str
    ) -> SystemOneResponse | ClassificationFailure:
        try:
            return await self._get_client().system_one(
                state={"file": file.source},
                questions=self._build_questions(instruction),
            )
        except TypeSafeError as exc:
            return ClassificationFailure(reason=str(exc))

    def _get_client(self) -> AsyncTypeSafeClient:
        """One client per classifier, so its connections are reused across requests."""
        if self._client is None:
            self._client = AsyncTypeSafeClient(model=self.model)
        return self._client

    def _build_questions(self, instruction: str) -> dict[str, Noul]:
        return {
            verdict: Noul(
                instructions=instruction,
                criteria=(
                    None if field.description is None else {"true": field.description}
                ),
            )
            for verdict, field in self.model_provider.get_model().model_fields.items()
        }

    def _read_verdict(
        self, response: SystemOneResponse
    ) -> Verdicts | ClassificationFailure:
        model = self.model_provider.get_model()
        missing = tuple(
            name for name in model.model_fields if name not in response.nouls
        )
        if missing:
            return ClassificationFailure(
                reason=f"Jev gave no answer for: {', '.join(missing)}"
            )
        try:
            return model.model_validate(
                {name: answer.noul for name, answer in response.nouls.items()}
            )
        except ValidationError as exc:
            return ClassificationFailure(
                reason=f"probabilities do not match the verdicts: {exc}"
            )
