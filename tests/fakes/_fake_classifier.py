from collections.abc import Callable, Collection

from pydantic import BaseModel

from agentic_hooks.classifier import ClassificationFailure, SourceFile


class FakeClassifier:
    """A ``ClassifierProtocol`` that answers every file with ``answer``.

    ``answer`` may be a verdict model, a ClassificationFailure, or a function
    from the file to either.
    """

    def __init__(
        self,
        answer: BaseModel
        | ClassificationFailure
        | Callable[[SourceFile], BaseModel | ClassificationFailure],
    ) -> None:
        self._answer = answer
        self.seen: list[SourceFile] = []
        self.instructions: list[str] = []

    async def classify(
        self, file: SourceFile, instruction: str
    ) -> BaseModel | ClassificationFailure:
        self.seen.append(file)
        self.instructions.append(instruction)
        return self._answer(file) if callable(self._answer) else self._answer

    async def classify_all(
        self, files: Collection[SourceFile], instruction: str
    ) -> tuple[BaseModel, ...] | ClassificationFailure:
        results = [await self.classify(file, instruction) for file in files]
        for result in results:
            if isinstance(result, ClassificationFailure):
                return result
        return tuple(r for r in results if isinstance(r, BaseModel))
