from typing import ClassVar

from pydantic import Field

from agentic_hooks.hooks.dto_method_check import CheckSuite, FileChecker
from agentic_hooks.hooks.stop_dto_methods import DtoStopHook
from agentic_hooks.hooks.stop_typeguard_actions import BrandedReviewChecker


class FileChecksStopHook(DtoStopHook):
    """The DTO, validator and branded action checks as one Stop gate."""

    checker: FileChecker = Field(
        default_factory=lambda data: CheckSuite(
            checkers=(
                CheckSuite(
                    cache_config=data["cache"],
                    classifier_config=data["classifier"],
                ),
                BrandedReviewChecker(
                    cache_config=data["cache"],
                    classifier_config=data["classifier"],
                ),
            )
        )
    )

    identifier: ClassVar[str] = "file-checks"

    title: ClassVar[str] = "File check"
