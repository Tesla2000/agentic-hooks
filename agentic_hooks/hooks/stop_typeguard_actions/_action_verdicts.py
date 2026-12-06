from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import ModelProvider, Probability


class ActionVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    redundant_check: Probability = Field(
        description=(
            "perform validates again or has a fallback branch, such as "
            "returning the input unchanged, handling None, a missing index "
            "or an unaffordable state, for a situation can_be_performed "
            "already rejects."
        )
    )
    incomplete_check: Probability = Field(
        description=(
            "perform relies on something can_be_performed does not check: "
            "an index, lookup or .index() call that can miss, a value that "
            "can be absent, or stock, time or queue room that is never "
            "compared."
        )
    )
    unbranded: Probability = Field(
        description=(
            "can_be_performed does real validation but narrows to a plain "
            "input type instead of a private brand type, so the input of "
            "perform is not proven to be validated."
        )
    )


class ActionCriteria(ModelProvider[ActionVerdicts]):
    def get_model(self) -> type[ActionVerdicts]:
        return ActionVerdicts
