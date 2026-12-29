from collections.abc import Mapping
from typing import ClassVar, Protocol, assert_never, runtime_checkable

from pydantic import BaseModel, ConfigDict, InstanceOf

from agentic_hooks.classifier.cache._cache import Cache
from agentic_hooks.classifier.cache._cache_type import CacheType

from ._is_type_validator import IsTypeValidator


@runtime_checkable
class _IsTypeValidator(Protocol):
    type_field_name: str

    def validate_is_type(self, config: Mapping[str, object]) -> object: ...  # ignore


class CacheFactory[Value: BaseModel](BaseModel):
    """Builds the cache of ``Value`` that ``config`` describes.

    ``config`` names the cache with its ``type`` and holds every argument of
    that cache's class, which validates them. Only a cache whose package is
    installed can be built, and its module is imported when it is built.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    is_type_validator: InstanceOf[_IsTypeValidator] = IsTypeValidator()

    def create_cache(self, config: Mapping[str, object]) -> Cache[Value]:  # ignore
        type_ = self._pick_installed_type(config)
        arguments = self._extract_arguments(config)
        match type_:
            case CacheType.SQLITE:
                from agentic_hooks.classifier.cache import sqlite  # ignore

                return sqlite.SqliteCache.model_validate(arguments)
            case CacheType.MYSQL:
                from agentic_hooks.classifier.cache import mysql  # ignore

                return mysql.MysqlCache.model_validate(arguments)
            case CacheType.POSTGRES:
                from agentic_hooks.classifier.cache import postgres  # ignore

                return postgres.PostgresCache.model_validate(arguments)
            case _:
                assert_never(type_)

    def _pick_installed_type(self, config: Mapping[str, object]) -> CacheType:  # ignore
        type_ = CacheType(self.is_type_validator.validate_is_type(config))
        if type_ not in CacheType.list_installed():
            options = ", ".join(option.value for option in CacheType.list_installed())
            raise ValueError(
                f"{type_.value} needs the {type_.package} package, which is "
                f"not installed; available: {options}"
            )
        return type_

    def _extract_arguments(
        self, config: Mapping[str, object]
    ) -> dict[str, object]:  # ignore
        return {
            name: value
            for name, value in config.items()
            if name != self.is_type_validator.type_field_name
        }
