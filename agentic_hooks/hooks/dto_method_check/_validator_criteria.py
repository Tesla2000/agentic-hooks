from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.dto_method_check._validator_verdicts import ValidatorVerdicts


class ValidatorCriteria(ModelProvider[ValidatorVerdicts]):
    def get_model(self) -> type[ValidatorVerdicts]:
        return ValidatorVerdicts
