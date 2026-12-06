from collections.abc import Mapping
from typing import ClassVar, Protocol, assert_never, runtime_checkable

from pydantic import BaseModel, ConfigDict, InstanceOf

from agentic_hooks.classifier._classifier import Classifier
from agentic_hooks.classifier._classifier_type import ClassifierType

from ._is_type_validator import IsTypeValidator


@runtime_checkable
class _IsTypeValidator(Protocol):
    type_field_name: str

    def validate_is_type(self, config: Mapping[str, object]) -> object: ...


class ClassifierFactory[Verdicts: BaseModel](BaseModel):
    """Builds the classifier of ``Verdicts`` that ``config`` describes.

    ``config`` names the classifier with its ``type`` and holds every argument
    of that classifier's class, which validates them. Only a classifier whose
    package is installed can be built, and its module is imported when it is
    built.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    is_type_validator: InstanceOf[_IsTypeValidator] = IsTypeValidator()

    def create_classifier(self, config: Mapping[str, object]) -> Classifier[Verdicts]:
        type_ = self._installed_type(config)
        arguments = self._arguments(config)
        match type_:
            case ClassifierType.JEV:
                from agentic_hooks.classifier import _jev  # ignore

                return _jev.JevClassifier.model_validate(arguments)
            case ClassifierType.OPENAI:
                from agentic_hooks.classifier import _openai  # ignore

                return _openai.OpenAIClassifier.model_validate(arguments)
            case ClassifierType.LITELLM:
                from agentic_hooks.classifier import _litellm  # ignore

                return _litellm.LiteLLMClassifier.model_validate(arguments)
            case _:
                assert_never(type_)

    def _installed_type(self, config: Mapping[str, object]) -> ClassifierType:
        type_ = ClassifierType(self.is_type_validator.validate_is_type(config))
        if type_ not in ClassifierType.installed():
            options = ", ".join(option.value for option in ClassifierType.installed())
            raise ValueError(
                f"{type_.value} needs the {type_.package} package, which is "
                f"not installed; available: {options}"
            )
        return type_

    def _arguments(self, config: Mapping[str, object]) -> dict[str, object]:
        return {
            name: value
            for name, value in config.items()
            if name != self.is_type_validator.type_field_name
        }
