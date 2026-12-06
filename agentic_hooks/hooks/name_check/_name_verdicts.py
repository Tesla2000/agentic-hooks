from pydantic import BaseModel, ConfigDict


class NameVerdicts(BaseModel):
    """Base of the verdict models: every field is a way a name can be wrong."""

    model_config = ConfigDict(frozen=True, extra="forbid")
