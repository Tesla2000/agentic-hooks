from enum import Enum
from importlib.util import find_spec
from typing import Self


class ClassifierType(str, Enum):
    JEV = "jev"
    LUNA = "luna"

    @property
    def package(self) -> str:
        """The package this classifier needs."""
        return _PACKAGES[self]

    @classmethod
    def list_installed(cls) -> tuple[Self, ...]:
        """The classifiers whose package is installed."""
        return tuple(type_ for type_ in cls if find_spec(type_.package) is not None)


_PACKAGES = {
    ClassifierType.JEV: "typesafe_sdk",
    ClassifierType.LUNA: "openai",
}
