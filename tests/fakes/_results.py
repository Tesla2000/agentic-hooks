from agentic_hooks.hooks._command_result import CommandResult


def ok(stdout: str = "", stderr: str = "") -> CommandResult:
    return CommandResult(returncode=0, stdout=stdout, stderr=stderr)


def failed(stdout: str = "", stderr: str = "") -> CommandResult:
    return CommandResult(returncode=1, stdout=stdout, stderr=stderr)


def nothing_collected(stdout: str = "no tests ran") -> CommandResult:
    return CommandResult(returncode=5, stdout=stdout, stderr="")
