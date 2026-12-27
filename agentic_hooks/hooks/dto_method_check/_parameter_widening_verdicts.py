from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import Probability


class ParameterWideningVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    widenable: Probability = Field(
        description=(
            "The method's parameter is annotated with a concrete container, "
            "such as a list, dict, set or tuple, but the body only reads it "
            "(iterates, indexes, takes len or checks membership), so an "
            "abstract type such as Iterable, Sequence, Mapping or Collection "
            "would accept more callers. Not so when the body mutates the "
            "argument, calls a method only the concrete type has, or the "
            "method overrides a signature it must match."
        )
    )
