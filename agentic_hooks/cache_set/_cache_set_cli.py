import sys
from collections.abc import Mapping

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from agentic_hooks.cache_set._verdict_recorder import VerdictRecorder
from agentic_hooks.cache_set._verdict_topic import VerdictTopic
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType


class CacheSetCli(BaseSettings):
    """Sets a cached verdict by hand. For the user only, never for Claude."""

    model_config = SettingsConfigDict(cli_kebab_case=True, cli_prog_name="cache_set")

    check: VerdictTopic = Field(description="The check whose answer changes.")
    source: str = Field(description="What the check asks about.")
    verdict: str = Field(description="The new answer as JSON of the verdict model.")
    cache: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value},
        description="The cache config as JSON.",
    )

    def save_verdict(self) -> None:
        """Appends the verdict to the check's cache and prints what is stored."""
        result = VerdictRecorder().record(
            self.check, self.source, self.verdict, self.cache
        )
        sys.stdout.write(f"{result}\n")
        sys.exit(1 if result.startswith("Failed") else 0)

    # pydantic-settings starts the command named cli_cmd.
    cli_cmd = save_verdict
