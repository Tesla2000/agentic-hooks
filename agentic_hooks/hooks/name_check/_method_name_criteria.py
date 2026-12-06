from pydantic import Field

from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from agentic_hooks.hooks.name_check._name_verdicts import NameVerdicts


class _MethodNameVerdicts(NameVerdicts):
    not_verb: Probability = Field(
        description=(
            "The method name does not start with a verb: it is a bare noun, a "
            "noun phrase, an adjective or a participle, such as total, result, "
            "village_list or queued_buildings. Not so for imperative verbs "
            "such as get_x or build_x, predicates such as is_x, has_x or "
            "can_x, conversions such as to_x or from_x, or names such as "
            "perform and can_be_performed. When unsure, it is false."
        )
    )


class MethodNameCriteria(ModelProvider[NameVerdicts]):
    def get_model(self) -> type[NameVerdicts]:
        return _MethodNameVerdicts
