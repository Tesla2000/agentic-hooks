import json
import runpy
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from pydantic import BaseModel

from agentic_hooks.cache_set import CacheSetCli, VerdictRecorder, VerdictTopic
from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import Cache, CacheFailure
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.hooks.name_check._name_form import NameForm


def _config(tmp_path: Path) -> dict[str, object]:
    return {"type": "sqlite", "connector": {"path": str(tmp_path / "c.sqlite3")}}


def _read_name(tmp_path: Path, name: str) -> NameForm | None:
    cache = CacheFactory[NameForm]().create_cache(
        {
            **_config(tmp_path),
            "model_provider": VerdictTopic.NAMES.verdict_provider,
            "namespace": VerdictTopic.NAMES.cache_namespace,
        }
    )
    stored = cache.get(SourceFile(label="a.py", source=name))
    assert isinstance(stored, NameForm)
    return stored


@pytest.mark.parametrize("topic", list(VerdictTopic))
def test_every_topic_has_a_namespace_and_provider(topic: VerdictTopic) -> None:
    assert topic.cache_namespace
    assert topic.verdict_provider.get_model()


def test_a_recorded_verdict_is_what_the_check_reads(tmp_path: Path) -> None:
    result = VerdictRecorder().record(
        VerdictTopic.NAMES, "max_level", '{"verb": 0.4}', _config(tmp_path)
    )
    assert json.loads(result) == {"verb": 0.4}
    assert _read_name(tmp_path, "max_level") == NameForm(verb=0.4)


def test_the_last_recorded_verdict_wins(tmp_path: Path) -> None:
    recorder = VerdictRecorder()
    recorder.record(VerdictTopic.NAMES, "x", '{"verb": 0.1}', _config(tmp_path))
    recorder.record(VerdictTopic.NAMES, "x", '{"verb": 0.9}', _config(tmp_path))
    assert _read_name(tmp_path, "x") == NameForm(verb=0.9)


def test_a_verdict_that_does_not_fit_the_model_is_refused(tmp_path: Path) -> None:
    result = VerdictRecorder().record(
        VerdictTopic.NAMES, "x", '{"noun": 1}', _config(tmp_path)
    )
    assert result.startswith("Failed")


def test_a_cache_that_cannot_be_built_is_refused(tmp_path: Path) -> None:
    result = VerdictRecorder().record(
        VerdictTopic.NAMES, "x", '{"verb": 1}', {"type": "nope"}
    )
    assert result.startswith("Failed")


def test_an_unwritable_cache_is_reported(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("")
    config = {"type": "sqlite", "connector": {"path": str(blocked / "c.sqlite3")}}
    result = VerdictRecorder().record(VerdictTopic.NAMES, "x", '{"verb": 1}', config)
    assert result.startswith("Failed")


def test_the_command_prints_the_stored_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = CacheSetCli(
        check=VerdictTopic.NAMES,
        source="x",
        verdict='{"verb": 0.4}',
        cache=_config(tmp_path),
    )
    with pytest.raises(SystemExit) as exit_info:
        cli.cli_cmd()
    assert exit_info.value.code == 0
    assert json.loads(capsys.readouterr().out) == {"verb": 0.4}


def test_the_command_exits_one_on_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli = CacheSetCli(
        check=VerdictTopic.NAMES,
        source="x",
        verdict="{}",
        cache=_config(tmp_path),
    )
    with pytest.raises(SystemExit) as exit_info:
        cli.cli_cmd()
    assert exit_info.value.code == 1
    assert capsys.readouterr().out.startswith("Failed")


def test_the_default_cache_is_chosen_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    cli = CacheSetCli(check=VerdictTopic.NAMES, source="x", verdict="{}")
    assert cli.cache == {"type": "sqlite"}


def test_the_module_runs_from_the_command_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "cache_set",
            "--check",
            "names",
            "--source",
            "x",
            "--verdict",
            '{"verb": 0.4}',
            "--cache",
            json.dumps(_config(tmp_path)),
        ],
    )
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("agentic_hooks.cache_set", run_name="__main__")
    assert exit_info.value.code == 0
    assert json.loads(capsys.readouterr().out) == {"verb": 0.4}


class _ForgetfulCache(Cache[NameForm]):
    def _read(self, file: SourceFile) -> str | None | CacheFailure:
        return None

    def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        return None


class _ForgetfulFactory(CacheFactory[BaseModel]):
    def create_cache(self, config: Mapping[str, object]) -> Cache[BaseModel]:
        return _ForgetfulCache(model_provider=VerdictTopic.NAMES.verdict_provider)  # type: ignore[arg-type,return-value]


def test_a_verdict_that_cannot_be_read_back_is_reported() -> None:
    result = VerdictRecorder(cache_factory=_ForgetfulFactory()).record(
        VerdictTopic.NAMES, "x", '{"verb": 1}', {}
    )
    assert result.startswith("Failed")


def test_importing_the_module_does_not_run_it() -> None:
    namespace = runpy.run_module(
        "agentic_hooks.cache_set.__main__", run_name="agentic_hooks.imported"
    )
    assert "CacheSetCli" in namespace
