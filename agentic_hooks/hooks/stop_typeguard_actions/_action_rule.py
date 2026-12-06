from pydantic import BaseModel, ConfigDict

from agentic_hooks.classifier.model_provider import Probability


class ActionRule(BaseModel):
    """What to tell the author once a verdict's probability reaches ``threshold``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    line: str
    threshold: Probability = 0.5
