from pydantic import BaseModel, ConfigDict


class PathReplacement(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    container: str
    replacement: str
