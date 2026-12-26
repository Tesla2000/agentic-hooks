import asyncio

from pydantic import BaseModel, Field

from agentic_hooks.classifier import ClassificationFailure, Classifier, SourceFile
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import MemoryCache


class _Value(BaseModel):
    text: str


class _Provider(ModelProvider[_Value]):
    def get_model(self) -> type[_Value]:
        return _Value


class _ThreadRecordingCache(MemoryCache[_Value]):
    async def _read(self, file: SourceFile) -> str | None:
        return None


class _CountingClassifier(Classifier[_Value]):
    running: list[int] = Field(default_factory=list)
    peaks: list[int] = Field(default_factory=list)

    async def _ask(
        self, file: SourceFile, instruction: str
    ) -> _Value | ClassificationFailure:
        self.running.append(1)
        self.peaks.append(len(self.running))
        await asyncio.sleep(0.01)
        self.running.pop()
        return _Value(text=file.source)


async def test_calls_are_limited_under_concurrent_reads() -> None:
    classifier = _CountingClassifier(
        model_provider=_Provider(),
        cache=_ThreadRecordingCache(model_provider=_Provider()),
        max_concurrency=3,
    )
    files = tuple(SourceFile(label="a.py", source=str(i)) for i in range(10))
    verdicts = await classifier.classify_all(files, "q")
    assert verdicts == tuple(_Value(text=file.source) for file in files)
    assert max(classifier.peaks) <= 3


async def test_files_with_the_same_source_are_asked_once() -> None:
    classifier = _CountingClassifier(
        model_provider=_Provider(),
        cache=_ThreadRecordingCache(model_provider=_Provider()),
    )
    files = (
        SourceFile(label="a.py", source="same"),
        SourceFile(label="b.py", source="same"),
        SourceFile(label="c.py", source="other"),
    )
    verdicts = await classifier.classify_all(files, "q")
    assert verdicts == (_Value(text="same"), _Value(text="same"), _Value(text="other"))
    assert len(classifier.peaks) == 2
