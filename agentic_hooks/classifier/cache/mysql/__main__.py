from pydantic_settings import CliApp

from agentic_hooks.classifier.cache.mysql import MysqlCacheSetCli

if __name__ == "__main__":
    CliApp().run(MysqlCacheSetCli)
