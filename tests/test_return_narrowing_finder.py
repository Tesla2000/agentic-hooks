import pytest

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check._return_narrowing_finder import (
    ReturnNarrowingFinder,
)


def _in_class(method: str) -> SourceFile:
    return SourceFile("m.py", f"class C:\n{method}")


@pytest.mark.parametrize(
    "method",
    [
        "    def is_capital(self) -> bool:\n        return True\n",
        "    def names(self) -> list[str]:\n        return []\n",
        "    async def fetch(self) -> int:\n        return 1\n",
        "    def guard(self) -> bool:\n        raise ValueError\n",
        "    @property\n    def size(self) -> int:\n        return 1\n",
    ],
)
def test_a_method_with_a_widenable_return_is_reported(method: str) -> None:
    (report,) = ReturnNarrowingFinder().find_reports(_in_class(method))
    assert report.class_name == "C"
    assert report.method in method
    assert report.annotation in {"bool", "list[str]", "int"}
    assert f"def {report.method}(" in report.source
    assert "class C" not in report.source


@pytest.mark.parametrize(
    "base", ["Action", "Action[_Proven]", "actions.Action[_Proven]"]
)
def test_perform_of_an_action_is_not_reported(base: str) -> None:
    method = "    def perform(self) -> Account:\n        return 1\n"
    source = SourceFile("m.py", f"class C({base}):\n{method}")
    assert ReturnNarrowingFinder().find_reports(source) == ()


@pytest.mark.parametrize(
    "header",
    ["class C(Action):\n    def build", "class C(Service[Action]):\n    def perform"],
)
def test_other_methods_are_still_reported(header: str) -> None:
    source = SourceFile("m.py", f"{header}(self) -> Account:\n        return 1\n")
    assert len(ReturnNarrowingFinder().find_reports(source)) == 1


def test_the_report_names_the_file_and_the_annotation() -> None:
    (report,) = ReturnNarrowingFinder().find_reports(
        _in_class("    def is_capital(self) -> bool:\n        return True\n")
    )
    assert (report.label, report.method, report.annotation, report.line) == (
        "m.py",
        "is_capital",
        "bool",
        2,
    )


@pytest.mark.parametrize(
    "method",
    [
        "    def f(self) -> bool: ...\n",
        "    def f(self) -> bool:\n        pass\n",
        "    def f(self) -> bool:\n        'Docstring only.'\n",
        "    def f(self) -> bool:\n        raise NotImplementedError\n",
        "    def f(self) -> bool:\n        raise NotImplementedError()\n",
        "    @abstractmethod\n    def f(self) -> bool:\n        return True\n",
        "    @overload\n    def f(self, x: int) -> bool: ...\n",
        "    @typing.overload\n    def f(self, x: int) -> bool: ...\n",
        "    def f(self) -> Literal[True]:\n        return True\n",
        "    def f(self) -> typing.Literal[True]:\n        return True\n",
        "    def f(self) -> None:\n        pass\n",
        "    def f(self) -> NoReturn:\n        raise ValueError\n",
        "    def f(self) -> typing.NoReturn:\n        raise ValueError\n",
        "    def f(self) -> Never:\n        raise ValueError\n",
    ],
)
def test_a_method_already_as_narrow_or_fixed_by_contract_is_not_reported(
    method: str,
) -> None:
    assert ReturnNarrowingFinder().find_reports(_in_class(method)) == ()


def test_a_method_with_no_return_annotation_is_not_reported() -> None:
    method = "    def f(self):\n        return True\n"
    assert ReturnNarrowingFinder().find_reports(_in_class(method)) == ()


def test_a_body_that_mixes_a_stub_and_real_code_is_reported() -> None:
    method = "    def f(self) -> bool:\n        pass\n        return True\n"
    assert len(ReturnNarrowingFinder().find_reports(_in_class(method))) == 1


def test_a_generic_subscript_is_not_mistaken_for_a_literal() -> None:
    method = "    def f(self) -> Optional[int]:\n        return 1\n"
    assert len(ReturnNarrowingFinder().find_reports(_in_class(method))) == 1


def test_module_level_functions_are_not_reported() -> None:
    source = "def is_capital() -> bool:\n    return True\n"
    assert ReturnNarrowingFinder().find_reports(SourceFile("m.py", source)) == ()


def test_unparseable_source_has_no_reports() -> None:
    assert ReturnNarrowingFinder().find_reports(SourceFile("m.py", "class (:")) == ()
    assert ReturnNarrowingFinder().find_reports(SourceFile("m.py", "x = 1\0")) == ()
