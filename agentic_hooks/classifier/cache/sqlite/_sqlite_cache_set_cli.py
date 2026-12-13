from pydantic import BaseModel, Field

from agentic_hooks.classifier.cache.put_manually import CacheSetCli
from agentic_hooks.classifier.cache.sqlite._cache_connector import CacheConnector
from agentic_hooks.classifier.cache.sqlite._sqlite_cache import SqliteCache


class SqliteCacheSetCli(CacheSetCli):
    """Sets a cached verdict by hand in a SQLite database."""

    connector: CacheConnector = Field(
        default_factory=CacheConnector, description="Where the database is."
    )

    def create_cache(self) -> SqliteCache[BaseModel]:
        return SqliteCache(
            model_provider=self.model_provider(),
            namespace=self.namespace,
            connector=self.connector,
        )
