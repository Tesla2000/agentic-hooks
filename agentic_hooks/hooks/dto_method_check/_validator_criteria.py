from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import ModelProvider, Probability


class ValidatorVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    hints: Probability = Field(
        description=(
            "The validator's rule can be stated by the field types alone: "
            "a Literal or union of allowed values, a narrower field type, "
            "an Annotated constraint such as Field(ge=...), or a separate "
            "subclass per case. Writing it as a type hint would make the "
            "validator unnecessary. Not so when the rule needs runtime "
            "logic that types cannot state: comparing the values of several "
            "fields, looking up data, arithmetic on values, or checking "
            "external state."
        )
    )


class ValidatorCriteria(ModelProvider[ValidatorVerdicts]):
    def get_model(self) -> type[ValidatorVerdicts]:
        return ValidatorVerdicts
