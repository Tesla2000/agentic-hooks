from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.dto_method_check._return_narrowing_verdicts import (
    ReturnNarrowingVerdicts,
)


class ReturnNarrowingCriteria(ModelProvider[ReturnNarrowingVerdicts]):
    def get_model(self) -> type[ReturnNarrowingVerdicts]:
        return ReturnNarrowingVerdicts
