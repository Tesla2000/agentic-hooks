from pydantic_settings import CliApp

from agentic_hooks.classifier.cache.postgres import PostgresCacheSetCli

if __name__ == "__main__":
    CliApp().run(PostgresCacheSetCli)
