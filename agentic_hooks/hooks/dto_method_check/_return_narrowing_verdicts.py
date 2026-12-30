from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import Probability


class ReturnNarrowingVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    narrowable: Probability = Field(
        description=(
            "Answer yes only if every return in the method gives the same type, "
            "the code shows what it is, and it is more specific than the return "
            "annotation. Answer no if a returned value really is of the annotated "
            "type, or if the code does not show what type it is. "
            "A Literal is more specific than bool: answer yes when the "
            "annotation is bool and every return is True, or every return is "
            "False. "
            "Yes: `def names(self) -> Sequence[str]: return ['a']`. "
            "No: `def names(self) -> Sequence[str]: return self.store.read_names()`."
        )
    )
