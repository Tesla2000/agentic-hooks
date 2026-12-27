from pydantic import ConfigDict

from agentic_hooks.hooks.dto_method_check._method_report import MethodReport


class ReturnNarrowingReport(MethodReport):
    """One method whose return annotation the classifier may narrow."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    annotation: str
