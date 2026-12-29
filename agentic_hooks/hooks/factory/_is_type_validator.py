from collections.abc import Mapping
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

_MISSING_VALUE = object()


class IsTypeValidator(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    type_field_name: str = "type"

    def validate_is_type(self, config: Mapping[str, object]) -> object:  # ignore
        type_ = config.get(self.type_field_name, _MISSING_VALUE)
        if type_ is _MISSING_VALUE:
            raise ValueError(f"{self.type_field_name} is required")
        return type_
