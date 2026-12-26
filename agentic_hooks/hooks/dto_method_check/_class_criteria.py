from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.dto_method_check._class_verdicts import ClassVerdicts


class ClassCriteria(ModelProvider[ClassVerdicts]):
    def get_model(self) -> type[ClassVerdicts]:
        return ClassVerdicts
