# ruff: file-ignore[implicit-namespace-package]
"""Payload of a Stop hook request, as read by the shared gates."""

from typing import NamedTuple


class StopRequest(NamedTuple):
    session_id: str
    transcript_path: str
