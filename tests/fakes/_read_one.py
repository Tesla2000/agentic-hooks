from pydantic import BaseModel

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import CacheFailure, CacheProtocol


async def read_one[Value: BaseModel](
    cache: CacheProtocol[Value], file: SourceFile
) -> Value | None | CacheFailure:
    values = await cache.get_all((file,))
    if isinstance(values, CacheFailure):
        return values
    return values[0]
