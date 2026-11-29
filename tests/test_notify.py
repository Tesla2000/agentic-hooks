import io
import runpy
import struct
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from notify import Notification

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "notify.py"


class TestShouldPlay:
    @staticmethod
    def test_plays_when_no_background_tasks() -> None:
        assert Notification.should_play(io.StringIO('{"hook": 1}'))

    @staticmethod
    def test_silent_while_background_tasks_run() -> None:
        stream = io.StringIO('{"background_tasks": [{"id": 1}]}')
        assert not Notification.should_play(stream)

    @staticmethod
    def test_empty_background_tasks_still_play() -> None:
        assert Notification.should_play(io.StringIO('{"background_tasks": []}'))

    @staticmethod
    def test_invalid_json_plays() -> None:
        assert Notification.should_play(io.StringIO("{nope"))

    @staticmethod
    def test_non_object_payload_plays() -> None:
        assert Notification.should_play(io.StringIO("[1, 2]"))


class TestPlay:
    @staticmethod
    def test_pipes_samples_to_pacat() -> None:
        with patch.object(
            subprocess, subprocess.run.__name__, autospec=True
        ) as run:
            Notification.play()
        command = run.call_args.args[0]
        assert command == Notification.PLAYER
        assert len(run.call_args.kwargs["input"]) == len(Notification._samples())

    @staticmethod
    def test_missing_pacat_is_ignored() -> None:
        with patch.object(
            subprocess, subprocess.run.__name__, autospec=True, side_effect=OSError("no pacat")
        ):
            Notification.play()


class TestSamples:
    @staticmethod
    def test_sample_count_matches_the_score() -> None:
        expected = sum(
            int(Notification.RATE * gap * Notification.NOTE_SHARE)
            + int(Notification.RATE * (gap - gap * Notification.NOTE_SHARE))
            for _, gap in Notification.SCORE
        )
        assert len(Notification._samples()) == 2 * expected

    @staticmethod
    def test_samples_stay_within_amplitude() -> None:
        values = struct.unpack(
            f"<{len(Notification._samples()) // 2}h", Notification._samples()
        )
        assert max(abs(value) for value in values) <= Notification.AMPLITUDE

    @staticmethod
    def test_rest_after_a_note_is_silent() -> None:
        note = Notification._note(440.0, 0.2)
        assert note[-1] == 0
        assert all(value == 0 for value in note[-100:])

    @staticmethod
    def test_envelope_fades_in_and_out() -> None:
        length = 10_000
        assert Notification._envelope(0, length) == 0.0
        assert Notification._envelope(length // 2, length) == 1.0
        assert Notification._envelope(length, length) == 0.0


class TestEntrypoint:
    @staticmethod
    def test_plays_for_a_finished_session(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
        with patch.object(subprocess, subprocess.run.__name__, autospec=True) as run:
            runpy.run_path(str(_SCRIPT), run_name="__main__")
        run.assert_called_once()

    @staticmethod
    def test_stays_silent_while_background_work_runs(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(
            sys, "stdin", io.StringIO('{"background_tasks": [1]}')
        )
        with patch.object(subprocess, subprocess.run.__name__, autospec=True) as run:
            runpy.run_path(str(_SCRIPT), run_name="__main__")
        run.assert_not_called()
