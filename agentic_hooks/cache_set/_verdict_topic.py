from enum import StrEnum

from pydantic import BaseModel

from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.dto_method_check import ClassCriteria, ValidatorCriteria
from agentic_hooks.hooks.name_check._name_form import NameFormProvider
from agentic_hooks.hooks.stop_typeguard_actions import ActionCriteria


class VerdictTopic(StrEnum):
    """The topics whose cached verdict can be set by hand.

    ``cache_namespace`` and ``verdict_provider`` are the ones the check itself
    builds its cache with, so a value set here is the value the check reads.
    """

    NAMES = "names"
    CLASSES = "classes"
    VALIDATORS = "validators"
    ACTIONS = "actions"

    @property
    def cache_namespace(self) -> str:
        """The namespace the check keeps its cached answers under."""
        return _NAMESPACES[self]

    @property
    def verdict_provider(self) -> ModelProvider[BaseModel]:
        """The provider of the verdict model the check stores."""
        return _PROVIDERS[self]()


_NAMESPACES = {
    VerdictTopic.NAMES: "NameForm",
    VerdictTopic.CLASSES: ClassCriteria.__name__,
    VerdictTopic.VALIDATORS: ValidatorCriteria.__name__,
    VerdictTopic.ACTIONS: ActionCriteria.__name__,
}

_PROVIDERS: dict[VerdictTopic, type[ModelProvider[BaseModel]]] = {
    VerdictTopic.NAMES: NameFormProvider,
    VerdictTopic.CLASSES: ClassCriteria,
    VerdictTopic.VALIDATORS: ValidatorCriteria,
    VerdictTopic.ACTIONS: ActionCriteria,
}
