import pymysql
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from pymysql.connections import Connection


class MysqlConnector(BaseSettings):
    """Opens a connection to an existing MySQL database.

    Every setting can come from a ``MYSQL_``-prefixed environment variable
    (``MYSQL_HOST``, ``MYSQL_PASSWORD``, ...). The database must already exist;
    the table is created when missing.
    """

    model_config = SettingsConfigDict(frozen=True, extra="forbid", env_prefix="MYSQL_")

    host: str = "localhost"
    port: int = 3306
    user: str = "root"
    password: SecretStr = SecretStr("")
    database: str = "agentic_hooks"
    connect_timeout: int = 5
    schema_sql: str = (
        "CREATE TABLE IF NOT EXISTS verdicts ("
        "cache_key CHAR(64) PRIMARY KEY, cache_value TEXT NOT NULL)"
    )

    def connect(self) -> Connection | pymysql.MySQLError | OSError:
        try:
            connection = pymysql.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password.get_secret_value(),
                database=self.database,
                connect_timeout=self.connect_timeout,
                autocommit=True,
            )
        except (pymysql.MySQLError, OSError) as exc:
            return exc
        try:
            with connection.cursor() as cursor:
                cursor.execute(self.schema_sql)
        except pymysql.MySQLError as exc:
            connection.close()
            return exc
        return connection
