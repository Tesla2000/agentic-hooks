from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.dto_method_check._parameter_widening_verdicts import (
    ParameterWideningVerdicts,
)


class ParameterWideningCriteria(ModelProvider[ParameterWideningVerdicts]):
    def get_model(self) -> type[ParameterWideningVerdicts]:
        return ParameterWideningVerdicts
