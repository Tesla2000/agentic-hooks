from agentic_hooks.classifier.model_provider import ModelProvider
from agentic_hooks.hooks.dto_method_check._action_verdicts import ActionVerdicts


class ActionCriteria(ModelProvider[ActionVerdicts]):
    def get_model(self) -> type[ActionVerdicts]:
        return ActionVerdicts
