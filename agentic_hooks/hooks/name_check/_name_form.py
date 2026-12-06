from pydantic import BaseModel, ConfigDict

from agentic_hooks.classifier.model_provider import ModelProvider, Probability


class NameForm(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    verb: Probability


class NameFormProvider(ModelProvider[NameForm]):
    def get_model(self) -> type[NameForm]:
        return NameForm
