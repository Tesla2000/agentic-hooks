import struct
from pathlib import Path
from typing import ClassVar

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks.notifier import Notifier
from tests import payloads


class _Recorder(CommandRunner):
    calls: ClassVar[list[tuple[tuple[str, ...], bytes | None]]] = []

    def run(
        self,
        command: tuple[str, ...],
        cwd: Path | None = None,
        timeout: float | None = None,
        stdin: bytes | None = None,
    ) -> CommandResult | None:
        self.calls.append((command, stdin))
        return None


def _notifier() -> Notifier:
    _Recorder.calls.clear()
    return Notifier(runner=_Recorder())


def _sample_count(notifier: Notifier) -> int:
    return sum(
        int(notifier.rate * gap * notifier.note_share)
        + int(notifier.rate * (gap - gap * notifier.note_share))
        for _, gap in notifier.score
    )


async def test_plays_the_chime_through_pacat() -> None:
    notifier = _notifier()
    assert await notifier.run(payloads.notification()) == ClaudeExitCode.SUCCESS
    ((command, data),) = _Recorder.calls
    assert command == (
        "pacat",
        "--rate",
        "44100",
        "--channels",
        "1",
        "--format",
        "s16le",
    )
    assert len(data) == 2 * _sample_count(notifier)


async def test_samples_are_16_bit_and_within_the_volume() -> None:
    notifier = _notifier()
    await notifier.run(payloads.stop())
    data = _Recorder.calls[0][1]
    samples = struct.unpack(f"<{len(data) // 2}h", data)
    peak = max(abs(sample) for sample in samples)
    assert 0 < peak <= int(notifier.vol * notifier.amplitude)


async def test_a_tone_fades_in_and_out() -> None:
    _Recorder.calls.clear()
    notifier = Notifier(score=((440.0, 0.1),), note_share=1.0, runner=_Recorder())
    await notifier.run(payloads.stop())
    ((_, data),) = _Recorder.calls
    tone = struct.unpack(f"<{len(data) // 2}h", data)
    peak = max(abs(sample) for sample in tone)
    assert tone[0] == 0
    assert abs(tone[-1]) < peak / 10


async def test_silent_while_background_tasks_run() -> None:
    notifier = _notifier()
    payload = payloads.stop(background_tasks=(payloads.shell_task(),))
    assert await notifier.run(payload) == ClaudeExitCode.SUCCESS
    assert _Recorder.calls == []


async def test_a_stop_without_background_tasks_plays() -> None:
    notifier = _notifier()
    await notifier.run(payloads.stop())
    assert len(_Recorder.calls) == 1


async def test_the_score_is_configurable() -> None:
    _Recorder.calls.clear()
    notifier = Notifier(score=((440.0, 0.1),), runner=_Recorder())
    await notifier.run(payloads.stop())
    ((_, data),) = _Recorder.calls
    assert len(data) == 2 * _sample_count(notifier)
