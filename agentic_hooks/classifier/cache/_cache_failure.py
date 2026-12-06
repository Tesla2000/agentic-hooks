from pydantic import BaseModel, ConfigDict


class CacheFailure(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: str
