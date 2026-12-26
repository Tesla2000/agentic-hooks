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

    @classmethod
    def identify(cls) -> str:
        return "file-checks"

    @classmethod
    def title(cls) -> str:
        return "File check"
