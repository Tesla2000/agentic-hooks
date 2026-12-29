from collections.abc import Collection
from typing import Protocol, runtime_checkable

from pydantic import BaseModel

from agentic_hooks.classifier._classification_failure import ClassificationFailure
from agentic_hooks.classifier._source_file import SourceFile


@runtime_checkable
class ClassifierProtocol[Verdicts: BaseModel](Protocol):
    """What a checker needs from a classifier: a verdict model per source file.

    A protocol, not a base class, so a field of this type keeps the instance it
    is given. Pydantic copies an instance of a generic model subclass into the
    field's own parametrization instead.
    """

    async def classify(
        self, file: SourceFile, instruction: str
    ) -> Verdicts | ClassificationFailure: ...

    async def classify_all(
        self, files: Collection[SourceFile], instruction: str
    ) -> tuple[Verdicts, ...] | ClassificationFailure: ...
