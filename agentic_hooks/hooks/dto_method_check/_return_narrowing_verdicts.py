from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import Probability


class ReturnNarrowingVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    narrowable: Probability = Field(
        description=(
            "The method's return annotation is an abstract or wider type, such "
            "as Sequence, Iterable, Collection, Mapping or a base class, but "
            "every value the method returns is one concrete type, such as a "
            "list, tuple, dict or set, so declaring that concrete type would "
            "be correct. Not so when the method overrides or implements a "
            "wider signature, when subclasses are expected to return other "
            "concrete types, when the abstract type is the contract, or when "
            "the method returns its input unchanged or any other value whose "
            "type is not fixed, such as a pydantic validator that passes an "
            "object-typed argument through. Returning object is then correct."
        )
    )
