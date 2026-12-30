import pytest

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.stop_typeguard_actions._action_finder import ActionFinder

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
_NEW_TYPE = '_SchedulableAccount = NewType("_SchedulableAccount", A)\n'
_MISMATCH = "perform takes `{}` but can_be_performed narrows to `_SchedulableAccount`"
_UNPROVEN = (
    "{} checks the input of {} but proves nothing to it; return TypeGuard[<brand>]"
)
_WRONG_GUARD = (
    "can_be_performed returns TypeIs; use TypeGuard so the negative branch "
    "is not narrowed"
)


def _reports(source: str) -> tuple[object, ...]:
    return ActionFinder().find_reports(SourceFile("actions.py", source))


def _problems(source: str) -> tuple[str, ...]:
    reports = ActionFinder().find_reports(SourceFile("actions.py", source))
    return tuple(problem for report in reports for problem in report.problems)


def test_a_branded_action_has_no_problems() -> None:
    reports = ActionFinder().find_reports(SourceFile("actions.py", _GOOD))
    assert [(r.label, r.name, r.line, r.problems) for r in reports] == [
        ("actions.py", "_Schedule", 4, ())
    ]


def test_the_source_holds_the_action_and_its_brand() -> None:
    (report,) = ActionFinder().find_reports(SourceFile("actions.py", _GOOD))
    assert "class _SchedulableAccount" in report.source
    assert "class _Schedule" in report.source


def test_the_source_of_an_action_with_a_foreign_brand_is_only_the_action() -> None:
    source = _GOOD.split("\n\n", 1)[1]
    (report,) = ActionFinder().find_reports(SourceFile("actions.py", source))
    assert "class _SchedulableAccount" not in report.source


def test_a_class_without_both_methods_is_not_an_action() -> None:
    assert _reports(f"class Half:\n{_CHECK}") == ()
    assert _reports(f"class Half:\n{_PERFORM}") == ()


def test_an_abstract_check_is_skipped() -> None:
    source = (
        "class Base:\n"
        "    @abstractmethod\n"
        "    def can_be_performed(self, account: A) -> TypeGuard[T]: ...\n"
        "    def perform(self, account: T) -> A: ...\n"
    )
    assert _reports(source) == ()


def test_an_abstract_check_through_a_module_call_is_skipped() -> None:
    source = (
        "class Base:\n"
        "    @abc.abstractmethod()\n"
        "    def can_be_performed(self, account: A) -> TypeGuard[T]: ...\n"
        "    def perform(self, account: T) -> A: ...\n"
    )
    assert _reports(source) == ()


@pytest.mark.parametrize("header", ["class Base[T]:", "class Base[**P, T]:"])
def test_a_base_guarding_its_type_parameter_is_skipped(header: str) -> None:
    source = (
        f"{header}\n"
        "    def can_be_performed(self, account: A) -> TypeGuard[T]:\n"
        "        return True\n"
        "    def perform(self, account: T) -> A:\n"
        "        return account\n"
    )
    assert _reports(source) == ()


def test_a_missing_guard_is_a_problem() -> None:
    source = (
        "class _Wait:\n"
        "    def can_be_performed(self, account: A) -> bool:\n"
        "        return True\n"
        "    def perform(self, account: A) -> A:\n"
        "        return account\n"
    )
    assert _problems(source) == (_UNPROVEN.format("can_be_performed", "perform"),)


def test_a_pair_is_found_by_shape_whatever_its_names() -> None:
    source = (
        "class SettlerRulesGetter(BaseModel):\n"
        "    @staticmethod\n"
        "    def is_supported(tribe: Tribe) -> bool:\n"
        "        return tribe in SUPPORTED\n"
        "    @staticmethod\n"
        "    def get_rules(tribe: Tribe) -> Rules:\n"
        "        return RULES[tribe]\n"
    )
    assert _problems(source) == (_UNPROVEN.format("is_supported", "get_rules"),)


def test_the_execution_sharing_the_input_is_chosen() -> None:
    source = (
        "class C:\n"
        "    def other(self, seconds: float) -> None: ...\n"
        "    def allows(self, account: A) -> bool: ...\n"
        "    async def order(self, *, account: A) -> A: ...\n"
    )
    assert _problems(source) == (_UNPROVEN.format("allows", "order"),)


def test_a_type_guard_pairs_with_the_method_taking_its_type() -> None:
    source = _GOOD.replace("can_be_performed", "accepts").replace(
        "    def perform(",
        "    def describe(self, account: AccountProtocol) -> str: ...\n    def run(",
    )
    assert _problems(source) == ()


@pytest.mark.parametrize(
    "body",
    [
        "    def has(self, a: A) -> bool: ...\n    def get(self, b: B) -> B: ...\n",
        "    def has(self) -> bool: ...\n    def get(self) -> B: ...\n",
        "    def has(self, a: A) -> bool: ...\n    def too(self, a: A) -> bool: ...\n",
        "    def has(self, a: A) -> bool: ...\n    def _get(self, a: A) -> A: ...\n",
        "    def _has(self, a: A) -> bool: ...\n    def get(self, a: A) -> A: ...\n",
        "    def has(self, a) -> bool: ...\n    def get(self, a) -> A: ...\n",
        "    def has(self, a: A): ...\n    def get(self, a: A) -> A: ...\n",
        "    def has(self, a: A) -> list[A]: ...\n    def get(self, a: A) -> A: ...\n",
        (
            "    @property\n    def has(self) -> bool: ...\n"
            "    def get(self, a: A) -> A: ...\n"
        ),
        (
            "    @model_validator(mode='after')\n    def has(self, a: A) -> bool: ...\n"
            "    def get(self, a: A) -> A: ...\n"
        ),
    ],
    ids=[
        "different-inputs",
        "no-inputs",
        "two-checks",
        "private-execution",
        "private-check",
        "unannotated-inputs",
        "unannotated-return",
        "other-subscript-return",
        "property",
        "validator",
    ],
)
def test_methods_that_are_not_a_check_and_execution_pair(body: str) -> None:
    assert _reports(f"class C:\n{body}") == ()


def test_a_protocol_is_not_an_action() -> None:
    source = _GOOD.replace("(Action[_SchedulableAccount])", "(typing.Protocol)")
    assert _reports(source) == ()


@pytest.mark.parametrize("guard", ["TypeIs", "typing.TypeIs"])
def test_type_is_is_a_problem(guard: str) -> None:
    assert _problems(_GOOD.replace("TypeGuard", guard)) == (_WRONG_GUARD,)


def test_a_perform_parameter_that_differs_from_the_guard_is_a_problem() -> None:
    source = _GOOD.replace("account: _SchedulableAccount)", "account: AccountProtocol)")
    assert _problems(source) == (_MISMATCH.format("AccountProtocol"),)


def test_an_unannotated_perform_parameter_is_a_problem() -> None:
    source = _GOOD.replace("account: _SchedulableAccount)", "account)")
    assert _problems(source) == (_MISMATCH.format("an unannotated input"),)


def test_a_perform_without_a_parameter_is_a_problem() -> None:
    source = _GOOD.replace(
        "perform(self, account: _SchedulableAccount)", "perform(self)"
    )
    assert _problems(source) == (_MISMATCH.format("an unannotated input"),)


def test_a_perform_that_takes_a_positional_only_parameter_is_read() -> None:
    source = _GOOD.replace("perform(self, account:", "perform(self, /, account:")
    assert _problems(source) == ()


def test_a_private_new_type_brand_is_fine() -> None:
    assert _problems(_GOOD.replace(_BRAND, _NEW_TYPE)) == ()


def test_a_public_new_type_brand_is_a_problem() -> None:
    source = _GOOD.replace("_SchedulableAccount", "SchedulableAccount").replace(
        _BRAND.replace("_S", "S"),
        'SchedulableAccount = NewType("SchedulableAccount", A)\n',
    )
    assert _problems(source) == ("NewType brand `SchedulableAccount` must be private",)


def test_a_constructed_new_type_brand_is_a_problem() -> None:
    source = (
        _GOOD.replace(_BRAND, _NEW_TYPE) + "\nvalue = _SchedulableAccount(account)\n"
    )
    assert _problems(source) == ("brand `_SchedulableAccount` is constructed or cast",)


def test_a_new_type_assigned_to_something_else_is_ignored() -> None:
    source = _GOOD + '\nother, _SchedulableAccountX = 1, NewType("n", A)\n'
    assert _problems(source) == ()


def test_a_class_brand_without_the_never_member_is_a_problem() -> None:
    assert _problems(_GOOD.replace("__: Never", "_: Never")) == (
        _MEMBER_PROBLEM.format("_SchedulableAccount"),
    )


def test_a_class_brand_with_the_wrong_member_type_is_a_problem() -> None:
    assert len(_problems(_GOOD.replace("__: Never", "__: int"))) == 1


def test_a_class_brand_with_a_non_name_annotation_target_is_a_problem() -> None:
    assert len(_problems(_GOOD.replace("__: Never", "self.__: Never"))) == 1


def test_a_public_brand_is_a_problem() -> None:
    source = _GOOD.replace("_SchedulableAccount", "SchedulableAccount")
    assert _problems(source) == (_MEMBER_PROBLEM.format("SchedulableAccount"),)


def test_a_constructed_brand_is_a_problem() -> None:
    source = f"{_GOOD}\nvalue = _SchedulableAccount()\n"
    assert _problems(source) == ("brand `_SchedulableAccount` is constructed or cast",)


def test_a_cast_to_the_brand_is_a_problem() -> None:
    source = f"{_GOOD}\nvalue = cast(_SchedulableAccount, account)\n"
    assert _problems(source) == ("brand `_SchedulableAccount` is constructed or cast",)


def test_unrelated_calls_are_not_forgeries() -> None:
    source = f"{_GOOD}\nvalue = cast(int, 1)\nother = print(2)\nbare = cast()\n"
    assert _problems(source) == ()


def test_calls_through_other_expressions_are_not_forgeries() -> None:
    source = f"{_GOOD}\nfirst = make()()\nsecond = handlers[0]()\n"
    assert _problems(source) == ()


def test_a_brand_shared_by_two_actions_is_a_problem_for_each() -> None:
    second = _GOOD.split("\n\n", 1)[1].replace("_Schedule", "_Other")
    assert (
        _problems(f"{_GOOD}\n\n{second}")
        == ("brand `_SchedulableAccount` is shared by 2 actions",) * 2
    )


def test_a_plain_guard_with_no_local_brand_is_not_a_mechanical_problem() -> None:
    source = (
        "class _WaitSeconds(Action[Account]):\n"
        "    def can_be_performed(self, account: Account) -> TypeGuard[Account]:\n"
        "        return True\n"
        "    def perform(self, account: Account) -> Account:\n"
        "        return account\n"
    )
    assert _problems(source) == ()


def test_a_union_guard_is_compared_as_text() -> None:
    source = (
        "class _A:\n"
        "    def can_be_performed(self, account: X) -> TypeGuard[One | Two]:\n"
        "        return True\n"
        "    def perform(self, account: One | Two) -> X:\n"
        "        return account\n"
    )
    assert _problems(source) == ()


def test_unparseable_source_has_no_reports() -> None:
    assert _reports("class (:") == ()
    assert _reports("x = 1\0") == ()
