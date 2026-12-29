from pydantic import BaseModel, ConfigDict, InstanceOf, ValidationError

from agentic_hooks.classifier.model_provider import ModelProvider


class Parser[Value: BaseModel](BaseModel):
    """Reads a stored JSON text back into the model of ``model_provider``.

    A text that no longer fits the model is a miss, so ``parse`` gives None for
    it, and the caller asks again as if nothing were stored.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_provider: InstanceOf[ModelProvider[Value]]

    def parse(self, stored: str) -> Value | None:
        try:
            return self.model_provider.get_model().model_validate_json(stored)
        except ValidationError:
            return None
