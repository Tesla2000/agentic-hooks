import ast

from action_finder import ActionFinder

_BRAND = "class _SchedulableAccount(AccountProtocol):\n    __: Never\n\n"
_CHECK = (
    "    def can_be_performed(self, account: AccountProtocol)"
    " -> TypeGuard[_SchedulableAccount]:\n        return True\n"
)
_PERFORM = (
    "    def perform(self, account: _SchedulableAccount)"
    " -> AccountProtocol:\n        return account\n"
)
_MEMBER_PROBLEM = (
    "brand `{}` must be private and declare `__: Never` (a NewType brand "
    "cannot wrap a Protocol, so a Protocol input needs this member)"
)
_GOOD = f"{_BRAND}class _Schedule(Action[_SchedulableAccount]):\n{_CHECK}{_PERFORM}"


def _problems(source: str) -> tuple[str, ...]:
    reports = ActionFinder.reports(ast.parse(source), "actions.py")
    return tuple(problem for report in reports for problem in report.problems)


class TestActionFinderReports:
    @staticmethod
    def test_branded_action_has_no_problems() -> None:
        reports = ActionFinder.reports(ast.parse(_GOOD), "actions.py")
        assert [(r.label, r.name, r.line, r.problems) for r in reports] == [
            ("actions.py", "_Schedule", 4, ())
        ]

    @staticmethod
    def test_source_holds_action_and_brand() -> None:
        (report,) = ActionFinder.reports(ast.parse(_GOOD), "actions.py")
        assert "class _SchedulableAccount" in report.source
        assert "class _Schedule" in report.source

    @staticmethod
    def test_class_without_both_methods_is_not_an_action() -> None:
        source = f"class Half:\n{_CHECK}"
        assert ActionFinder.reports(ast.parse(source), "a.py") == ()

    @staticmethod
    def test_abstract_base_is_skipped() -> None:
        source = (
            "class Base:\n"
            "    @abstractmethod\n"
            "    def can_be_performed(self, account: A) -> TypeGuard[T]: ...\n"
            "    @abstractmethod\n"
            "    def perform(self, account: T) -> A: ...\n"
        )
        assert ActionFinder.reports(ast.parse(source), "a.py") == ()

    @staticmethod
    def test_generic_base_guarding_its_type_parameter_is_skipped() -> None:
        source = (
            "class Base[T]:\n"
            "    def can_be_performed(self, account: A) -> TypeGuard[T]:\n"
            "        return True\n"
            "    def perform(self, account: T) -> A:\n"
            "        return account\n"
        )
        assert ActionFinder.reports(ast.parse(source), "a.py") == ()


class TestActionFinderProblems:
    @staticmethod
    def test_missing_guard_is_reported() -> None:
        source = (
            "class _Wait:\n"
            "    def can_be_performed(self, account: A) -> bool:\n"
            "        return True\n"
            "    def perform(self, account: A) -> A:\n"
            "        return account\n"
        )
        assert _problems(source) == (
            "can_be_performed must return TypeGuard[<brand>]",
        )

    @staticmethod
    def test_type_is_is_reported() -> None:
        source = _GOOD.replace("TypeGuard", "TypeIs")
        assert _problems(source) == (
            "can_be_performed returns TypeIs; use TypeGuard so the negative "
            "branch is not narrowed",
        )

    @staticmethod
    def test_type_is_through_module_attribute_is_reported() -> None:
        source = _GOOD.replace("TypeGuard", "typing.TypeIs")
        assert _problems(source) == (
            "can_be_performed returns TypeIs; use TypeGuard so the negative "
            "branch is not narrowed",
        )

    @staticmethod
    def test_perform_parameter_mismatch_is_reported() -> None:
        source = _GOOD.replace(
            "account: _SchedulableAccount)", "account: AccountProtocol)"
        )
        assert _problems(source) == (
            "perform takes `AccountProtocol` but can_be_performed narrows "
            "to `_SchedulableAccount`",
        )

    @staticmethod
    def test_unannotated_perform_parameter_is_reported() -> None:
        source = _GOOD.replace("account: _SchedulableAccount)", "account)")
        assert _problems(source) == (
            "perform takes `an unannotated input` but can_be_performed "
            "narrows to `_SchedulableAccount`",
        )

    @staticmethod
    def test_private_new_type_brand_has_no_problem() -> None:
        source = _GOOD.replace(
            _BRAND, '_SchedulableAccount = NewType("_SchedulableAccount", A)\n'
        )
        assert _problems(source) == ()

    @staticmethod
    def test_public_new_type_brand_is_reported() -> None:
        source = _GOOD.replace("_SchedulableAccount", "SchedulableAccount").replace(
            _BRAND.replace("_S", "S"),
            'SchedulableAccount = NewType("SchedulableAccount", A)\n',
        )
        assert _problems(source) == (
            "NewType brand `SchedulableAccount` must be private",
        )

    @staticmethod
    def test_called_new_type_brand_is_reported() -> None:
        source = _GOOD.replace(
            _BRAND, '_SchedulableAccount = NewType("_SchedulableAccount", A)\n'
        ) + "\nvalue = _SchedulableAccount(account)\n"
        assert _problems(source) == (
            "brand `_SchedulableAccount` is constructed or cast",
        )

    @staticmethod
    def test_brand_without_never_member_is_reported() -> None:
        source = _GOOD.replace("__: Never", "_: Never")
        assert _problems(source) == (_MEMBER_PROBLEM.format("_SchedulableAccount"),)

    @staticmethod
    def test_brand_with_wrong_member_type_is_reported() -> None:
        source = _GOOD.replace("__: Never", "__: int")
        assert len(_problems(source)) == 1

    @staticmethod
    def test_public_brand_is_reported() -> None:
        source = _GOOD.replace("_SchedulableAccount", "SchedulableAccount")
        assert _problems(source) == (_MEMBER_PROBLEM.format("SchedulableAccount"),)

    @staticmethod
    def test_constructed_brand_is_reported() -> None:
        source = f"{_GOOD}\nvalue = _SchedulableAccount()\n"
        assert _problems(source) == (
            "brand `_SchedulableAccount` is constructed or cast",
        )

    @staticmethod
    def test_cast_brand_is_reported() -> None:
        source = f"{_GOOD}\nvalue = cast(_SchedulableAccount, account)\n"
        assert _problems(source) == (
            "brand `_SchedulableAccount` is constructed or cast",
        )

    @staticmethod
    def test_unrelated_call_is_not_a_forgery() -> None:
        source = f"{_GOOD}\nvalue = cast(int, 1)\nother = print(2)\n"
        assert _problems(source) == ()

    @staticmethod
    def test_shared_brand_is_reported_for_each_action() -> None:
        second = _GOOD.split("\n\n", 1)[1].replace("_Schedule", "_Other")
        source = f"{_GOOD}\n\n{second}"
        assert _problems(source) == (
            "brand `_SchedulableAccount` is shared by 2 actions",
        ) * 2

    @staticmethod
    def test_plain_account_guard_without_local_class_has_no_mechanical_problem() -> None:
        source = (
            "class _WaitSeconds(Action[Account]):\n"
            "    def can_be_performed(self, account: Account)"
            " -> TypeGuard[Account]:\n        return True\n"
            "    def perform(self, account: Account) -> Account:\n"
            "        return account\n"
        )
        assert _problems(source) == ()

    @staticmethod
    def test_union_guard_type_is_compared_as_text() -> None:
        source = (
            "class _A:\n"
            "    def can_be_performed(self, account: X)"
            " -> TypeGuard[One | Two]:\n        return True\n"
            "    def perform(self, account: One | Two) -> X:\n"
            "        return account\n"
        )
        assert _problems(source) == ()


class TestActionFinderCallShapes:
    @staticmethod
    def test_calls_through_other_expressions_are_not_forgeries() -> None:
        source = f"{_GOOD}\nfirst = make()()\nsecond = handlers[0]()\n"
        assert _problems(source) == ()

    @staticmethod
    def test_decorator_call_is_resolved_to_its_name() -> None:
        source = (
            "class Base:\n"
            "    @abc.abstractmethod()\n"
            "    def can_be_performed(self, account: A) -> TypeGuard[T]: ...\n"
            "    def perform(self, account: T) -> A: ...\n"
        )
        assert ActionFinder.reports(ast.parse(source), "a.py") == ()
