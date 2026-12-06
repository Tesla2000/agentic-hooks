from pydantic import Field

from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from agentic_hooks.hooks.name_check._name_verdicts import NameVerdicts


class _AttributeNameVerdicts(NameVerdicts):
    not_noun: Probability = Field(
        description=(
            "The field or property name is a verb or an action, such as "
            "get_total, run, build or compute_cost, so it reads like a method "
            "rather than a value. Not so for nouns and noun phrases such as "
            "level or resource_amount, or for booleans named is_x, has_x or by "
            "an adjective such as enabled. When unsure, it is false."
        )
    )


class AttributeNameCriteria(ModelProvider[NameVerdicts]):
    def get_model(self) -> type[NameVerdicts]:
        return _AttributeNameVerdicts
