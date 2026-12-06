from enum import StrEnum, auto

from pydantic import BaseModel, ConfigDict

from agentic_hooks.classifier.model_provider import ModelProvider


class Form(StrEnum):
    noun = auto()
    verb = auto()


class NameForm(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    form: Form


class NameFormProvider(ModelProvider[NameForm]):
    def get_model(self) -> type[NameForm]:
        return NameForm
