from pathlib import Path
from unittest.mock import patch

from typesafe_sdk import AsyncTypeSafeClient, NoulAnswer, SystemOneResponse, Usage

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check import CheckSuite, FileCriteria
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.dto_method_check._file_verdicts import FileVerdicts
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker
from agentic_hooks.hooks.stop_typeguard_actions._branded_review_checker import (
    BrandedReviewChecker,
)
from tests.dto_sources import DTO, VALIDATED


class TestFileCriteria:
    def test_the_model_holds_every_verdict_about_a_file(self) -> None:
        assert FileCriteria().get_model() is FileVerdicts
        assert set(FileVerdicts.model_fields) == {
            "data",
            "hints",
            "redundant_check",
            "incomplete_check",
            "unbranded",
        }

    async def test_every_check_of_a_file_shares_one_request(
        self, tmp_path: Path
    ) -> None:
        file = SourceFile(
            "a.py",
            DTO.source + VALIDATED.source + "class _Wait:\n"
            "    def can_be_performed(self, a: A) -> TypeGuard[B]:\n"
            "        return True\n"
            "    def perform(self, a: B) -> A:\n        return a\n",
        )
        response = SystemOneResponse(
            model="jev",
            usage=Usage(),
            answers={
                name: NoulAnswer(type="noul", noul=0.0)
                for name in FileVerdicts.model_fields
            },
        )
        with patch.object(
            AsyncTypeSafeClient,
            AsyncTypeSafeClient.system_one.__name__,
            autospec=True,
            return_value=response,
        ) as asked:
            cache = {
                "type": "sqlite",
                "connector": {"path": str(tmp_path / "c.sqlite3")},
            }
            await CheckSuite(
                checkers=(
                    DtoMethodChecker(cache_config=cache),
                    ValidatorChecker(cache_config=cache),
                )
            ).check((file,))
            await BrandedReviewChecker(cache_config=cache).check((file,))
        assert asked.call_count == 1
