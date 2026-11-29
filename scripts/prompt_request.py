# ruff: file-ignore[implicit-namespace-package]
"""Prompt text read from a UserPromptSubmit payload."""

from typing import NamedTuple


class PromptRequest(NamedTuple):
    prompt: str
