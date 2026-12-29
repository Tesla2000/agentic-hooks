from agentic_hooks.hooks.dto_method_check._return_narrowing_criteria import (
    ReturnNarrowingCriteria,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_verdicts import (
    ReturnNarrowingVerdicts,
)


class TestReturnNarrowingCriteria:
    def test_the_model_is_the_return_narrowing_verdicts(self) -> None:
        assert ReturnNarrowingCriteria().get_model() is ReturnNarrowingVerdicts
        assert list(ReturnNarrowingVerdicts.model_fields) == ["narrowable"]
        assert ReturnNarrowingVerdicts.model_fields["narrowable"].description
