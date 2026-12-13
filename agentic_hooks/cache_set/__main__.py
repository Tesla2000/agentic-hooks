from pydantic_settings import CliApp

from agentic_hooks.cache_set import CacheSetCli

if __name__ == "__main__":
    CliApp().run(CacheSetCli)
