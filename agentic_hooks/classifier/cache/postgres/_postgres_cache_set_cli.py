from pydantic import BaseModel, Field

from agentic_hooks.classifier.cache.postgres._postgres_cache import PostgresCache
from agentic_hooks.classifier.cache.postgres._postgres_connector import (
    PostgresConnector,
)
from agentic_hooks.classifier.cache.put_manually import CacheSetCli


class PostgresCacheSetCli(CacheSetCli):
    """Sets a cached verdict by hand in a PostgreSQL database."""

    connector: PostgresConnector = Field(
        default_factory=PostgresConnector, description="Where the database is."
    )

    def create_cache(self) -> PostgresCache[BaseModel]:
        return PostgresCache(
            model_provider=self.model_provider(),
            namespace=self.namespace,
            connector=self.connector,
        )
