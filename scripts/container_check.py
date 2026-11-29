# ruff: file-ignore[implicit-namespace-package]
"""Detects whether the hook is running inside the devcontainer."""

import os
from pathlib import Path


class ContainerCheck:
    @staticmethod
    def inside() -> bool:
        return (
            Path("/.dockerenv").exists() or os.environ.get("IS_SANDBOX") == "1"
        )
