import ast

from name_finder import NameFinder
from name_kind import NameKind

_SOURCE = (
    "class Village:\n"
    "    model_config = 1\n"
    "    level: int\n"
    "    _queue: tuple[int, ...]\n"
    "    @property\n"
    "    def total(self): ...\n"
    "    @total.setter\n"
    "    def total(self, value): ...\n"
    "    @model_validator(mode='after')\n"
    "    def check_all(self): ...\n"
    "    def __repr__(self): ...\n"
    "    def get_level(self): ...\n"
    "    async def _build_wall(self): ...\n"
)


def _entries() -> dict[tuple[NameKind, str], tuple[str, ...]]:
    found = NameFinder.entries(ast.parse(_SOURCE), "v.py")
    return {(entry.kind, entry.name): entry.siblings for entry in found}


class TestNameFinder:
    @staticmethod
    def test_fields_and_properties_are_attributes_with_stripped_underscores() -> None:
        assert {
            key for key in _entries() if key[0] is NameKind.attribute
        } == {
            (NameKind.attribute, "level"),
            (NameKind.attribute, "queue"),
            (NameKind.attribute, "total"),
        }

    @staticmethod
    def test_methods_skip_dunders_validators_and_setters() -> None:
        assert {key for key in _entries() if key[0] is NameKind.method} == {
            (NameKind.method, "get_level"),
            (NameKind.method, "build_wall"),
        }

    @staticmethod
    def test_siblings_are_same_kind_names_without_the_name_itself() -> None:
        assert _entries()[(NameKind.method, "get_level")] == ("build_wall",)

    @staticmethod
    def test_description_has_names_only() -> None:
        entry = NameFinder.entries(ast.parse(_SOURCE), "v.py")[0]
        assert "def " not in entry.description
        assert entry.class_name in entry.description
