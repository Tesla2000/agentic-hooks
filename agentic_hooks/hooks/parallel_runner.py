import asyncio

from claude_code_payloads import HookPayload

from agentic_hooks.claude_exit_code import ClaudeExitCode

from ._hook import Hook


class ParallelRunnerHook(Hook):
    """Run child hooks concurrently and report the most severe exit code.

    ClaudeExitCode values are ordered by severity (SUCCESS < NON_BLOCKING_ERROR
    < BLOCKING_ERROR), so the combined result is the maximum of the children's.

    A failing child does not stop the others: every child runs to completion,
    and any failure (exception, SystemExit, or a cancelled child) is reported
    through the error handler and counts as BLOCKING_ERROR.
    """

    hooks: tuple[Hook, ...] = ()

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        if not self.hooks:
            return ClaudeExitCode.SUCCESS
        outcomes = await asyncio.gather(
            *(hook.run(payload) for hook in self.hooks),
            return_exceptions=True,
        )
        return max(
            (self._code(hook, outcome) for hook, outcome in zip(self.hooks, outcomes)),
            default=ClaudeExitCode.SUCCESS,
        )

    def _code(
        self, hook: Hook, outcome: ClaudeExitCode | BaseException
    ) -> ClaudeExitCode:
        if isinstance(outcome, ClaudeExitCode):
            return outcome
        name = type(hook).__name__
        error = (
            outcome
            if isinstance(outcome, Exception)
            else RuntimeError(f"{type(outcome).__name__} raised by {name}: {outcome}")
        )
        return self.error_handler.handle(RuntimeError(f"{name} failed: {error}"))
