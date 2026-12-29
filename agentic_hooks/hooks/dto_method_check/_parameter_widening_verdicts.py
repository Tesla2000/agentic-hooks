from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import Probability


class ParameterWideningVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    widenable: Probability = Field(
        description=(
            "The method's parameter is annotated with a container that is "
            "narrower than the body needs, so a wider abstract type would "
            "accept more callers. A concrete container (list, dict, set or "
            "tuple) that the body only reads is a yes. So is a Sequence that "
            "the body never indexes or slices: iterating or checking "
            "membership only needs Iterable, and taking len needs Collection. "
            "An annotation that is already Iterable, Collection, Mapping, "
            "AbstractSet, Iterator, Callable or similar is never a yes. Not "
            "so when the body mutates the argument, calls a method only the "
            "concrete type has, or the method overrides a signature it must "
            "match."
        )
    )
