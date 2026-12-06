from typing import NamedTuple

from agentic_hooks.classifier._source_file import SourceFile


class CacheEntry(NamedTuple):
    file: SourceFile
    stored: str
