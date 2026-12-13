from enum import StrEnum, auto


class NameKind(StrEnum):
    class_ = "class"
    method = auto()
    attribute = auto()
