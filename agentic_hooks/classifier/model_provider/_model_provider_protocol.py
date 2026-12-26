from typing import Protocol, runtime_checkable

from pydantic import BaseModel


@runtime_checkable
class ModelProviderProtocol[Verdicts: BaseModel](Protocol):
    """What a checker needs from a provider: a model that answers its verdicts.

    A protocol, so one provider of a model with every verdict fits each checker.
    """

    def get_model(self) -> type[Verdicts]: ...
