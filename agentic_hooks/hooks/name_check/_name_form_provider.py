from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.name_check._name_form import NameForm


class NameFormProvider(ModelProvider[NameForm]):
    def get_model(self) -> type[NameForm]:
        return NameForm
