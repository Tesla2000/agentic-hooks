from pydantic import BaseModel, ConfigDict


class CommandResult(BaseModel):
    """What a finished command printed and how it exited."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    returncode: int
    stdout: str
    stderr: str

    @property
    def output(self) -> str:
        return self.stdout + self.stderr
