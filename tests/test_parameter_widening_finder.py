import pytest

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._parameter_widening_finder import (
    ParameterWideningFinder,
)


def _in_class(method: str) -> SourceFile:
    return SourceFile("m.py", f"class C:\n{method}")


def test_a_method_with_an_annotated_parameter_is_reported_with_it() -> None:
    method = "    def total(self, items: list[int]) -> int:\n        return 1\n"
    (report,) = ParameterWideningFinder().find_reports(_in_class(method))
    assert (report.label, report.class_name, report.method, report.line) == (
        "m.py",
        "C",
        "total",
        2,
    )
    assert report.parameters == "items: list[int]"
    assert "def total(" in report.source
    assert "class C" not in report.source


@pytest.mark.parametrize(
    ("signature", "parameters"),
    [
        ("self, *args: int, **kwargs: str", "args: int, kwargs: str"),
        ("self, *, key: str", "key: str"),
        ("self, x: int, /", "x: int"),
        ("self, x: int, cls: str", "x: int"),
    ],
)
def test_every_kind_of_annotated_parameter_counts(
    signature: str, parameters: str
) -> None:
    (report,) = ParameterWideningFinder().find_reports(
        _in_class(f"    def f({signature}) -> int:\n        return 1\n")
    )
    assert report.parameters == parameters


def test_self_is_never_reported_even_when_annotated() -> None:
    method = "    def f(self: 'C', x: int) -> int:\n        return 1\n"
    (report,) = ParameterWideningFinder().find_reports(_in_class(method))
    assert report.parameters == "x: int"


@pytest.mark.parametrize(
    "method",
    [
        "    def f(self, x) -> int:\n        return 1\n",
        "    def f(self) -> int:\n        return 1\n",
        "    def f(self, x: int) -> int: ...\n",
        "    @abstractmethod\n    def f(self, x: list[int]) -> int:\n        return 1\n",
        "    @overload\n    def f(self, x: list[int]) -> int: ...\n",
        "    def f(self, x: list[int]) -> None:\n        pass\n",
        "    def f(self, x: int) -> int:\n        raise NotImplementedError\n",
    ],
)
def test_a_method_with_nothing_to_widen_is_not_reported(method: str) -> None:
    assert ParameterWideningFinder().find_reports(_in_class(method)) == ()


def test_an_async_method_is_reported() -> None:
    method = "    async def fetch(self, items: list[int]) -> int:\n        return 1\n"
    assert len(ParameterWideningFinder().find_reports(_in_class(method))) == 1


def test_module_level_functions_are_not_reported() -> None:
    source = "def total(items: list[int]) -> int:\n    return 1\n"
    assert ParameterWideningFinder().find_reports(SourceFile("m.py", source)) == ()


def test_unparseable_source_has_no_reports() -> None:
    assert ParameterWideningFinder().find_reports(SourceFile("m.py", "class (:")) == ()
    assert ParameterWideningFinder().find_reports(SourceFile("m.py", "x = 1\0")) == ()


@pytest.mark.parametrize(
    "annotation",
    ["Mapping[str, int]", "typing.Mapping[str, int]", "collections.abc.Mapping"],
)
def test_mappings_are_never_reported(annotation: str) -> None:
    method = f"    def f(self, x: {annotation}) -> int:\n        return 1\n"
    assert ParameterWideningFinder().find_reports(_in_class(method)) == ()
