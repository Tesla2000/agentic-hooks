from agentic_hooks.hooks.dto_method_check._parameter_widening_criteria import (
    ParameterWideningCriteria,
)
from agentic_hooks.hooks.dto_method_check._parameter_widening_verdicts import (
    ParameterWideningVerdicts,
)


class TestParameterWideningCriteria:
    def test_the_model_is_the_parameter_widening_verdicts(self) -> None:
        assert ParameterWideningCriteria().get_model() is ParameterWideningVerdicts
        assert list(ParameterWideningVerdicts.model_fields) == ["widenable"]
        assert ParameterWideningVerdicts.model_fields["widenable"].description
