from pydantic_settings import CliApp

from agentic_hooks.classifier.cache.sqlite import SqliteCacheSetCli

if __name__ == "__main__":
    CliApp().run(SqliteCacheSetCli)
