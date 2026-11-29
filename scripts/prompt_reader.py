# ruff: file-ignore[implicit-namespace-package]
"""Reads the prompt from the hook's JSON payload on stdin."""

import json
from typing import TextIO

from prompt_request import PromptRequest


class PromptReader:
    @staticmethod
    def read(stream: TextIO) -> PromptRequest | None:
        payload = PromptReader._payload(stream)
        prompt = payload.get("prompt") if isinstance(payload, dict) else None
        if isinstance(prompt, str) and prompt:
            return PromptRequest(prompt)
        return None

    @staticmethod
    def _payload(stream: TextIO) -> object:
        try:
            return json.load(stream)
        except ValueError:
            return None
