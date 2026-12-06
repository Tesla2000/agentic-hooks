from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from agentic_hooks.classifier.cache._cache_type import CacheType


class DefaultCacheType(BaseSettings):
    """PostgreSQL when ``POSTGRES_URL`` is set, SQLite otherwise."""

    model_config = SettingsConfigDict(
        frozen=True, extra="forbid", env_prefix="POSTGRES_"
    )

    url: SecretStr | None = None

    @property
    def cache_type(self) -> CacheType:
        if self.url is None or not self.url.get_secret_value():
            return CacheType.SQLITE
        return CacheType.POSTGRES
