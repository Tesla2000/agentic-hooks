import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping
from contextlib import redirect_stdout
from io import StringIO
from typing import Protocol

from claude_code_payloads import Payload
from pydantic import (
    BaseModel,
    ConfigDict,
    TypeAdapter,
    ValidationError,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from agentic_hooks._output_merger import OutputMerger
from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks import Hook

_PAYLOAD_ADAPTER: TypeAdapter[Payload] = TypeAdapter(Payload)


class _HookConfig(BaseModel):
    """One hook as the user configures it: any mapping, which the hook factory reads.

    The runner only requires a mapping. The factory owns the keys it needs.
    """

    model_config = ConfigDict(frozen=True, extra="allow")


_HOOK_CONFIGS_ADAPTER: TypeAdapter[tuple[_HookConfig, ...]] = TypeAdapter(
    tuple[_HookConfig, ...]
)


class _CliRunner(BaseSettings):
    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        cli_parse_args=True,
        cli_kebab_case=True,
    )

    hooks: tuple[Hook, ...]

    async def cli_cmd(self) -> None:
        """Parse the Claude payload once and run the hooks in order.

        Stdin is validated against ``Payload``; a payload that matches no member
        is written to stderr and exits with a blocking error. Top-level hooks
        run one after another, each given the same parsed payload. A
        parallel_runner_hook passes it on to its children. The result is the
        most severe exit code.
        """
        try:
            payload = _PAYLOAD_ADAPTER.validate_json(sys.stdin.read())
        except ValidationError as e:
            sys.stderr.write(f"Unrecognised hook payload: {e}\n")
            sys.exit(ClaudeExitCode.BLOCKING_ERROR)
        codes: list[ClaudeExitCode] = []
        with redirect_stdout(StringIO()) as printed:
            for hook in self.hooks:
                codes.append(await hook.run(payload))
        sys.stdout.write(OutputMerger().merge(printed.getvalue()))
        sys.exit(max(codes, default=ClaudeExitCode.SUCCESS))


class _HookFactoryProtocol(Protocol):
    def create_hook(self, config: Mapping[str, object]) -> Hook: ...  # ignore


class HooksRunner(_CliRunner, ABC):
    @field_validator("hooks", mode="before")
    @classmethod
    def _validate_hooks(cls, v: object) -> tuple[Hook, ...]:
        configs = _HOOK_CONFIGS_ADAPTER.validate_python(v)
        factory = cls._create_hook_factory()
        return tuple(factory.create_hook(config.model_dump()) for config in configs)

    @classmethod
    @abstractmethod
    def _create_hook_factory(cls) -> _HookFactoryProtocol: ...
