# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic-settings>=2"]
# ///
"""Notification hook: play a short chime through PulseAudio.

Settings come from the constructor or NOTIFY__* env vars; NOTIFY__SCORE is
JSON: [[freq_hz, seconds], ...].
"""

import math
import struct
from typing import Literal

from claude_code_payloads import HookPayload
from claude_code_payloads.stop import StopPayload
from pydantic import Field

from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks._command_runner import CommandRunner
from agentic_hooks.hooks._hook import Hook


class Notifier(Hook):
    runner: CommandRunner = Field(default_factory=CommandRunner)
    rate: int = 44100
    vol: float = 0.35
    fade: float = 0.015
    amplitude: int = 32767
    note_share: float = 0.82
    score: tuple[tuple[float, float], ...] = (
        (523.3, 0.15),
        (659.3, 0.15),
        (784.0, 0.40),
    )

    async def _run(self, payload: HookPayload) -> Literal[ClaudeExitCode.SUCCESS]:
        if self.should_play(payload):
            self._play()
        return ClaudeExitCode.SUCCESS

    @property
    def player(self) -> tuple[str, ...]:
        return (
            "pacat",
            "--rate",
            str(self.rate),
            "--channels",
            "1",
            "--format",
            "s16le",
        )

    @staticmethod
    def should_play(payload: HookPayload) -> bool:
        # Non-empty background_tasks means the session is paused waiting on
        # background work, not actually done.
        return not (isinstance(payload, StopPayload) and payload.background_tasks)

    def _play(self) -> None:
        self.runner.run(self.player, stdin=self._render_samples())

    def _render_samples(self) -> bytes:
        samples = [
            sample
            for freq, gap in self.score
            for sample in self._render_note(freq, gap)
        ]
        return struct.pack(f"<{len(samples)}h", *samples)

    def _render_note(self, freq: float, gap: float) -> list[int]:
        note_dur = gap * self.note_share
        rest = [0] * int(self.rate * (gap - note_dur))
        return self._render_tone(freq, note_dur) + rest

    def _render_tone(self, freq: float, dur: float) -> list[int]:
        n = int(self.rate * dur)
        return [
            int(
                math.sin(2 * math.pi * freq * i / self.rate)
                * self._compute_envelope(i, n)
                * self.vol
                * self.amplitude
            )
            for i in range(n)
        ]

    def _compute_envelope(self, i: int, n: int) -> float:
        fade_n = int(self.rate * self.fade)
        return min(1.0, i / fade_n, (n - i) / fade_n)
