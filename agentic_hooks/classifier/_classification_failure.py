from pydantic import BaseModel, ConfigDict


class ClassificationFailure(BaseModel):
    model_config = ConfigDict(frozen=True)

    reason: str
