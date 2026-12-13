from pydantic import BaseModel, Field

from agentic_hooks.classifier.cache.mysql._mysql_cache import MysqlCache
from agentic_hooks.classifier.cache.mysql._mysql_connector import MysqlConnector
from agentic_hooks.classifier.cache.put_manually import CacheSetCli


class MysqlCacheSetCli(CacheSetCli):
    """Sets a cached verdict by hand in a MySQL database."""

    connector: MysqlConnector = Field(
        default_factory=MysqlConnector, description="Where the database is."
    )

    def create_cache(self) -> MysqlCache[BaseModel]:
        return MysqlCache(
            model_provider=self.model_provider(),
            namespace=self.namespace,
            connector=self.connector,
        )
