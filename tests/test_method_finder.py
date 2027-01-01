import pytest

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._method_finder import MethodFinder

_VALUE_HOLDER = "class Resources:\n    wood: int\n\n    def total(self) -> int:\n        return self.wood\n"


def _reports(source: str) -> tuple[object, ...]:
    return MethodFinder().find_reports(SourceFile(label="m.py", source=source))


def test_reports_the_class_its_methods_and_where_it_is() -> None:
    (report,) = MethodFinder().find_reports(SourceFile("m.py", _VALUE_HOLDER))
    assert (report.label, report.name, report.line) == ("m.py", "Resources", 1)
    assert report.forbidden_methods == ("total",)
    assert "def total" in report.source


def test_class_without_methods_is_not_reported() -> None:
    assert _reports("class A:\n    x: int\n") == ()


def test_dunders_are_not_methods() -> None:
    assert (
        _reports("class A:\n    def __repr__(self) -> str:\n        return ''\n") == ()
    )


@pytest.mark.parametrize(
    "decorator",
    [
        "@property",
        "@functools.cached_property",
        "@x.setter",
        "@x.getter",
        "@x.deleter",
        "@computed_field",
        "@field_validator('x')",
        "@model_validator(mode='after')",
    ],
)
def test_allowed_decorators_are_not_reported(decorator: str) -> None:
    source = f"class A:\n    {decorator}\n    def x(self) -> int:\n        return 1\n"
    assert _reports(source) == ()


@pytest.mark.parametrize(
    "method",
    [
        "def run(self) -> None:\n        pass",
        "@classmethod\n    def run(cls) -> None:\n        pass",
        "@staticmethod\n    def run() -> None:\n        pass",
        "async def run(self) -> None:\n        pass",
        "@some.thing(1)\n    def run(self) -> None:\n        pass",
        "@decorators[0]\n    def run(self) -> None:\n        pass",
    ],
)
def test_other_methods_are_reported(method: str) -> None:
    reports = MethodFinder().find_reports(
        SourceFile("m.py", f"class A:\n    {method}\n")
    )
    assert [report.forbidden_methods for report in reports] == [("run",)]


def test_nested_classes_are_found() -> None:
    source = "class Outer:\n    class Inner:\n        def run(self) -> None:\n            pass\n"
    assert [
        report.name
        for report in MethodFinder().find_reports(SourceFile("m.py", source))
    ] == ["Inner"]


@pytest.mark.parametrize(
    "bases", ["Protocol", "typing.Protocol", "Protocol[T]", "typing.Protocol[T]"]
)
def test_protocols_are_never_data_classes(bases: str) -> None:
    source = f"class A({bases}):\n    def run(self) -> None: ...\n"
    assert _reports(source) == ()


def test_other_bases_are_not_protocols() -> None:
    source = "class A(Base[T], other.Thing):\n    def run(self) -> None: ...\n"
    assert len(_reports(source)) == 1


def test_source_that_does_not_parse_has_no_reports() -> None:
    assert _reports("class (:") == ()


def test_source_with_null_bytes_has_no_reports() -> None:
    assert _reports("class A: pass\0") == ()


def test_test_modules_have_no_reports() -> None:
    assert MethodFinder().find_reports(SourceFile("test_m.py", _VALUE_HOLDER)) == ()


@pytest.mark.parametrize(
    "body",
    [
        "return self.model_copy(update={'x': x})",
        '"""Sets x."""\n        return self.model_copy(update={"x": x})',
    ],
)
def test_copy_returning_self_is_allowed(body: str) -> None:
    source = f"class A:\n    def with_x(self, x: int) -> Self:\n        {body}\n"
    assert _reports(source) == ()


@pytest.mark.parametrize(
    "method",
    [
        "def run(self) -> Self:\n        return self",
        "def run(self) -> Self:\n        return other.model_copy(update={})",
        "def run(self) -> Self:\n        return self.model_copy()",
        "def run(self) -> Self:\n        log()\n        return self.model_copy(update={})",
        "def run(self) -> A:\n        return self.model_copy(update={})",
        "def run(self):\n        return self.model_copy(update={})",
        "@classmethod\n    def run(cls) -> Self:\n        return self.model_copy(update={})",
        "async def run(self) -> Self:\n        return self.model_copy(update={})",
    ],
)
def test_anything_more_than_a_copy_is_reported(method: str) -> None:
    assert len(_reports(f"class A:\n    {method}\n")) == 1
