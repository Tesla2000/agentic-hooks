from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import ModelProvider, Probability


class NameForm(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    verb: Probability = Field(
        description="The identifier can be read as a command telling someone "
        "to do something, like `get_level` or `run`."
    )


class NameFormProvider(ModelProvider[NameForm]):
    def get_model(self) -> type[NameForm]:
        return NameForm
