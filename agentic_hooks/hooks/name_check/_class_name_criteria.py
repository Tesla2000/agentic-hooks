from pydantic import Field

from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from agentic_hooks.hooks.name_check._name_verdicts import NameVerdicts


class _ClassNameVerdicts(NameVerdicts):
    not_noun: Probability = Field(
        description=(
            "The class name is not a noun or noun phrase: it reads as an "
            "action or a description, such as ScheduleBuilding, WaitSeconds, "
            "GetCost or Buildable. Not so for names whose head is a noun, such "
            "as BuildingQueue, ResourceAmount, CostGetter or AccountProtocol. "
            "When unsure, it is false."
        )
    )


class ClassNameCriteria(ModelProvider[NameVerdicts]):
    def get_model(self) -> type[NameVerdicts]:
        return _ClassNameVerdicts
