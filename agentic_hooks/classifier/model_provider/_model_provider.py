from abc import ABC, abstractmethod

from pydantic import BaseModel, ConfigDict


class ModelProvider[Verdicts: BaseModel](BaseModel, ABC):
    """Provides the structured output model whose fields are the verdicts.

    Each field's name is a verdict, and its description says what that verdict means.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    @abstractmethod
    def get_model(self) -> type[Verdicts]: ...
