from pydantic import BaseModel, ConfigDict


class FactoryConfig(BaseModel):
    """A factory config as a user writes it: a type, plus the arguments of that type.

    The factory validates the arguments, so any field may be given.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    type: str | None = None
