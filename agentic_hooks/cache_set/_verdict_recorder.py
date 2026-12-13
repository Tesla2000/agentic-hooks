from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, InstanceOf, ValidationError

from agentic_hooks.cache_set._verdict_topic import VerdictTopic
from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import Cache, CacheFailure
from agentic_hooks.classifier.cache.factory import CacheFactory


class VerdictRecorder(BaseModel):
    """Appends one verdict to a check's cache and reads back what is stored.

    The verdict is validated against the check's own verdict model before it
    is written. Failures are returned as text, never raised.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    cache_factory: InstanceOf[CacheFactory[BaseModel]] = CacheFactory[BaseModel]()

    def record(
        self,
        check: VerdictTopic,
        source: str,
        verdict: str,
        cache_config: Mapping[str, object],
    ) -> str:
        """Sets the verdict of ``source`` in ``check``'s cache.

        Returns:
            The stored verdict as JSON, or ``Failed: ...`` with the reason.
        """
        provider = check.verdict_provider
        try:
            value = provider.get_model().model_validate_json(verdict)
            cache = self.cache_factory.create_cache(
                {
                    **cache_config,
                    "model_provider": provider,
                    "namespace": check.cache_namespace,
                }
            )
        except (ValidationError, ValueError) as exc:
            return f"Failed: {exc}"
        file = SourceFile(label="manual", source=source)
        failure = cache.set(file, value)
        if isinstance(failure, CacheFailure):
            return f"Failed: {failure.reason}"
        return self._read_back(cache, file)

    def _read_back(self, cache: Cache[BaseModel], file: SourceFile) -> str:
        stored = cache.get(file)
        if isinstance(stored, BaseModel):
            return stored.model_dump_json()
        return "Failed: the verdict was written but could not be read back"
