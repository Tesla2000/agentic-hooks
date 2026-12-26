from pydantic_settings import CliApp

from agentic_hooks.hooks.factory import HookFactory
from agentic_hooks.runner import HooksRunner


class _DefaultHooksRunner(HooksRunner):
    @classmethod
    def _create_hook_factory(cls) -> HookFactory:
        return HookFactory()


if __name__ == "__main__":
    CliApp().run(_DefaultHooksRunner)
