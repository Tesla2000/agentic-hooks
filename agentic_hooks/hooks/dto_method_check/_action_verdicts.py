from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import Probability


class ActionVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    redundant_check: Probability = Field(
        description=(
            "The executing method validates again or has a fallback branch "
            "for a situation the validating method already rejects."
        )
    )
    incomplete_check: Probability = Field(
        description=(
            "The executing method relies on a condition that the validating "
            "method does not validate. Each use in execution that could fail "
            "needs a matching validation, made in the validating method or "
            "delegated by it."
        )
    )
    unbranded: Probability = Field(
        description=(
            "The validating method does real validation but narrows to a "
            "plain input type instead of a private brand type, so the input "
            "of the executing method is not proven to be validated."
        )
    )
