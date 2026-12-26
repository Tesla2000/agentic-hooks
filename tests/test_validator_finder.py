import ast

import pytest

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._decorator_name import DecoratorName
from agentic_hooks.hooks.dto_method_check._validator_finder import ValidatorFinder

_MODEL = (
    "class A(BaseModel):\n"
    "    x: int\n"
    "\n"
    "    @model_validator(mode='after')\n"
    "    def check(self) -> 'A':\n"
    "        return self\n"
)


def _decorator(source: str) -> ast.expr:
    function = ast.parse(f"{source}\ndef f(): ...").body[0]
    assert isinstance(function, ast.FunctionDef)
    return function.decorator_list[0]


@pytest.mark.parametrize(
    ("decorator", "name"),
    [
        ("@property", "property"),
        ("@a.b.setter", "setter"),
        ("@validator('x')", "validator"),
        ("@a.b('x')", "b"),
        ("@items[0]", ""),
    ],
)
def test_decorator_name_is_its_plain_name(decorator: str, name: str) -> None:
    assert DecoratorName().find_name(_decorator(decorator)) == name


def test_finds_the_validator_with_its_whole_class() -> None:
    (report,) = ValidatorFinder().find_reports(SourceFile("m.py", _MODEL))
    assert (report.label, report.class_name, report.method, report.line) == (
        "m.py",
        "A",
        "check",
        5,
    )
    assert "class A" in report.source
    assert "x: int" in report.source


def test_other_decorators_are_not_validators() -> None:
    source = _MODEL.replace("model_validator(mode='after')", "field_validator('x')")
    assert ValidatorFinder().find_reports(SourceFile("m.py", source)) == ()


def test_attribute_style_decorators_count() -> None:
    source = _MODEL.replace("model_validator(", "pydantic.model_validator(")
    assert len(ValidatorFinder().find_reports(SourceFile("m.py", source))) == 1


def test_async_functions_are_not_validators() -> None:
    source = _MODEL.replace("def check", "async def check")
    assert ValidatorFinder().find_reports(SourceFile("m.py", source)) == ()


def test_unparseable_source_has_no_reports() -> None:
    assert ValidatorFinder().find_reports(SourceFile("m.py", "class (:")) == ()
    assert ValidatorFinder().find_reports(SourceFile("m.py", "x = 1\0")) == ()
