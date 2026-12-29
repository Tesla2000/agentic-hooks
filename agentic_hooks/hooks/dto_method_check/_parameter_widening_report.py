from pydantic import ConfigDict

from agentic_hooks.hooks.dto_method_check._method_report import MethodReport


class ParameterWideningReport(MethodReport):
    """One method with annotated parameters the classifier may widen."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parameters: str
