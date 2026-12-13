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
        "CREATE TABLE IF NOT EXISTS verdict_events ("
        "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
        "recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
        "check_name TEXT NOT NULL, code_hash CHAR(64) NOT NULL, "
        "code TEXT NOT NULL, label TEXT NOT NULL, project TEXT NOT NULL, "
        "verdict TEXT NOT NULL); "
        "CREATE INDEX IF NOT EXISTS verdict_events_lookup "
        "ON verdict_events (check_name, code_hash, id)"
    )

    async def connect(self) -> psycopg.AsyncConnection | psycopg.Error | OSError:
        try:
            connection = await psycopg.AsyncConnection.connect(
                self.url.get_secret_value(),
                connect_timeout=self.connect_timeout,
                autocommit=True,
            )
        except (psycopg.Error, OSError) as exc:
            return exc
        try:
            async with connection.cursor() as cursor:
                await cursor.execute(self.schema_sql.encode())
        except (psycopg.errors.UniqueViolation, psycopg.errors.DuplicateTable):
            return connection  # another connection created the table first
        except psycopg.Error as exc:
            await connection.close()
            return exc
        return connection
