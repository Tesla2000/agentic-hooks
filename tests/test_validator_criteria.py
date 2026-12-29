from agentic_hooks.hooks.dto_method_check._validator_criteria import ValidatorCriteria
from agentic_hooks.hooks.dto_method_check._validator_verdicts import ValidatorVerdicts


class TestValidatorCriteria:
    def test_the_model_is_the_validator_verdicts(self) -> None:
        assert ValidatorCriteria().get_model() is ValidatorVerdicts
        assert list(ValidatorVerdicts.model_fields) == ["hints"]
        assert ValidatorVerdicts.model_fields["hints"].description
