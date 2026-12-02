import ast

import pytest
from method_finder import MethodFinder

_VALUE_HOLDER = """
class Resources:
    wood: int

    def total(self) -> int:
        return self.wood
"""


class TestMethodFinder:
    @staticmethod
    def test_reports_class_with_plain_method() -> None:
        reports = MethodFinder.reports(ast.parse(_VALUE_HOLDER))
        assert [report.name for report in reports] == ["Resources"]
        assert reports[0].forbidden_methods == ("total",)

    @staticmethod
    def test_class_without_methods_is_not_reported() -> None:
        assert MethodFinder.reports(ast.parse("class A:\n    x: int\n")) == ()

    @staticmethod
    @pytest.mark.parametrize(
        "decorator",
        [
            "@property",
            "@functools.cached_property",
            "@x.setter",
            "@x.deleter",
            "@computed_field",
            "@field_validator('x')",
            "@model_validator(mode='after')",
        ],
    )
    def test_allowed_decorators_are_not_reported(decorator: str) -> None:
        source = (
            "class A:\n"
            f"    {decorator}\n"
            "    def x(self) -> int:\n"
            "        return 1\n"
        )
        assert MethodFinder.reports(ast.parse(source)) == ()

    @staticmethod
    @pytest.mark.parametrize(
        "method",
        [
            "def run(self) -> None:\n        pass",
            "@classmethod\n    def run(cls) -> None:\n        pass",
            "@staticmethod\n    def run() -> None:\n        pass",
            "async def run(self) -> None:\n        pass",
        ],
    )
    def test_other_methods_are_reported(method: str) -> None:
        source = f"class A:\n    {method}\n"
        reports = MethodFinder.reports(ast.parse(source))
        assert [report.forbidden_methods for report in reports] == [("run",)]

    @staticmethod
    def test_dunder_methods_are_allowed() -> None:
        source = "class A:\n    def __eq__(self, other: object) -> bool:\n        return True\n"
        assert MethodFinder.reports(ast.parse(source)) == ()

    @staticmethod
    def test_nested_class_with_method_is_reported_alone() -> None:
        source = (
            "class Outer:\n"
            "    class Inner:\n"
            "        def run(self) -> None:\n"
            "            pass\n"
        )
        reports = MethodFinder.reports(ast.parse(source))
        assert [report.name for report in reports] == ["Inner"]
        assert reports[0].line == 2


class TestMethodFinderOtherDecorators:
    @staticmethod
    def test_decorator_that_is_not_a_name_is_not_allowed() -> None:
        source = (
            "class A:\n"
            "    @handlers[0]\n"
            "    def run(self) -> None:\n"
            "        pass\n"
        )
        reports = MethodFinder.reports(ast.parse(source))
        assert [report.forbidden_methods for report in reports] == [("run",)]


class TestMethodFinderProtocols:
    @staticmethod
    @pytest.mark.parametrize(
        "base",
        ["Protocol", "typing.Protocol", "Protocol[T]", "Base, Protocol"],
    )
    def test_protocol_methods_are_not_reported(base: str) -> None:
        source = (
            f"class Shape({base}):\n"
            "    wood: int\n\n"
            "    def model_copy(self) -> Self: ...\n"
        )
        assert MethodFinder.reports(ast.parse(source)) == ()

    @staticmethod
    def test_class_extending_a_protocol_subclass_is_still_reported() -> None:
        source = (
            "class Impl(Shape):\n"
            "    def total(self) -> int:\n"
            "        return 1\n"
        )
        assert [r.name for r in MethodFinder.reports(ast.parse(source))] == [
            "Impl"
        ]

    @staticmethod
    def test_protocol_nested_in_a_class_does_not_hide_the_outer_class() -> None:
        source = (
            "class Outer:\n"
            "    def total(self) -> int:\n"
            "        return 1\n\n"
            "    class Inner(Protocol):\n"
            "        def go(self) -> None: ...\n"
        )
        assert [r.name for r in MethodFinder.reports(ast.parse(source))] == [
            "Outer"
        ]
