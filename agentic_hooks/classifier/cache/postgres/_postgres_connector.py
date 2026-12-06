import psycopg
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class PostgresConnector(BaseSettings):
    """Opens a connection to the PostgreSQL database that ``url`` names.

    Every setting can come from a ``POSTGRES_``-prefixed environment variable
    (``POSTGRES_URL``, ``POSTGRES_CONNECT_TIMEOUT``). The database must already
    exist; the table is created when missing.
    """

    model_config = SettingsConfigDict(
        frozen=True, extra="forbid", env_prefix="POSTGRES_"
    )

    url: SecretStr = SecretStr("")
    connect_timeout: int = 5
    schema_sql: str = (
        "CREATE TABLE IF NOT EXISTS verdicts ("
        "cache_key CHAR(64) PRIMARY KEY, cache_value TEXT NOT NULL)"
    )

    def connect(self) -> psycopg.Connection | psycopg.Error | OSError:
        try:
            connection = psycopg.connect(
                self.url.get_secret_value(),
                connect_timeout=self.connect_timeout,
                autocommit=True,
            )
        except (psycopg.Error, OSError) as exc:
            return exc
        try:
            with connection.cursor() as cursor:
                cursor.execute(self.schema_sql.encode())
        except (psycopg.errors.UniqueViolation, psycopg.errors.DuplicateTable):
            return connection  # another connection created the table first
        except psycopg.Error as exc:
            connection.close()
            return exc
        return connection
