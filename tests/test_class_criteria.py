from agentic_hooks.hooks.dto_method_check._class_criteria import ClassCriteria
from agentic_hooks.hooks.dto_method_check._class_verdicts import ClassVerdicts


class TestClassCriteria:
    def test_the_model_is_the_class_verdicts(self) -> None:
        assert ClassCriteria().get_model() is ClassVerdicts

    def test_its_only_verdict_is_a_probability_with_a_description(self) -> None:
        field = ClassVerdicts.model_fields["data"]
        assert list(ClassVerdicts.model_fields) == ["data"]
        assert field.description
        assert ClassVerdicts(data=1.0).data == 1.0
