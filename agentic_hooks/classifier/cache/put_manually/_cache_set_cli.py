import sys
from abc import ABC, abstractmethod

from pydantic import BaseModel, Field, ImportString, InstanceOf, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.cache._cache_protocol import CacheProtocol
from agentic_hooks.classifier.model_provider import ModelProvider


class CacheSetCli(BaseSettings, ABC):
    """Sets a cached verdict by hand. For the user only, never for Claude.

    Each kind of cache subclasses this next to itself. The subclass adds the
    options its own cache needs, such as where its database is, and says how to
    build the cache from them. The verdict is then put into that cache, so a new
    kind of cache brings its own command and nothing here changes.
    """

    model_config = SettingsConfigDict(cli_kebab_case=True, cli_prog_name="put_manually")

    model_provider: ImportString[InstanceOf[type[ModelProvider[BaseModel]]]] = Field(
        description="Import path of the check's provider, such as "
        "agentic_hooks.hooks.name_check.NameFormProvider."
    )
    namespace: str = Field(
        description="The namespace the check stores under, such as NameForm."
    )
    source: str = Field(description="What the check asks about.")
    verdict: str = Field(description="The new answer as JSON of the verdict model.")

    @abstractmethod
    def create_cache(self) -> CacheProtocol[BaseModel]:
        """Builds the cache from this command's options."""

    async def cli_cmd(self) -> None:
        """Puts the verdict into the cache and prints what is stored."""
        cache = self.create_cache()
        try:
            value = cache.model_provider.get_model().model_validate_json(self.verdict)
        except ValidationError as exc:
            sys.stdout.write(f"Failed: {exc}\n")
            sys.exit(1)
        failure = await cache.put(SourceFile(label="manual", source=self.source), value)
        if isinstance(failure, CacheFailure):
            sys.stdout.write(f"Failed: {failure.reason}\n")
            sys.exit(1)
        sys.stdout.write(f"{value.model_dump_json()}\n")
