from pydantic import BaseModel, ConfigDict

from agentic_hooks.hooks.stop_typeguard_actions._action_method import ActionMethod


class ActionShape(BaseModel):
    """A method that checks an input and the method that runs after it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    check: ActionMethod
    execution: ActionMethod
