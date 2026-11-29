#!/usr/bin/env python3
"""Notification hook: play a short chime through PulseAudio.

Runs with the system python3 outside the project venv, so it uses the
standard library only.
"""

import json
import math
import struct
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # nosec B404
import sys
from typing import ClassVar, TextIO


class Notification:
    RATE: ClassVar[int] = 44100
    VOL: ClassVar[float] = 0.35
    FADE: ClassVar[float] = 0.015
    AMPLITUDE: ClassVar[int] = 32767
    NOTE_SHARE: ClassVar[float] = 0.82
    SCORE: ClassVar[tuple[tuple[float, float], ...]] = (
        (523.3, 0.15),
        (659.3, 0.15),
        (784.0, 0.40),
    )
    PLAYER: ClassVar[tuple[str, ...]] = (
        "pacat",
        "--rate",
        str(RATE),
        "--channels",
        "1",
        "--format",
        "s16le",
    )

    @staticmethod
    def should_play(stream: TextIO) -> bool:
        try:
            hook_input = json.load(stream)
        except ValueError:
            return True
        # Stop/SubagentStop payloads carry the harness's own live worker
        # state here (survives /compact and resume, unlike anything we could
        # reconstruct from the transcript): non-empty means the session is
        # paused waiting on background work, not actually done.
        tasks = (
            hook_input.get("background_tasks")
            if isinstance(hook_input, dict)
            else None
        )
        return not (isinstance(tasks, list) and tasks)

    @classmethod
    def play(cls) -> None:
        try:
            subprocess.run(cls.PLAYER, input=cls._samples(), check=False)
        except OSError:
            return

    @classmethod
    def _samples(cls) -> bytes:
        samples = [
            sample
            for freq, gap in cls.SCORE
            for sample in cls._note(freq, gap)
        ]
        return struct.pack(f"<{len(samples)}h", *samples)

    @classmethod
    def _note(cls, freq: float, gap: float) -> list[int]:
        note_dur = gap * cls.NOTE_SHARE
        rest = [0] * int(cls.RATE * (gap - note_dur))
        return cls._tone(freq, note_dur) + rest

    @classmethod
    def _tone(cls, freq: float, dur: float) -> list[int]:
        n = int(cls.RATE * dur)
        return [
            int(
                math.sin(2 * math.pi * freq * i / cls.RATE)
                * cls._envelope(i, n)
                * cls.VOL
                * cls.AMPLITUDE
            )
            for i in range(n)
        ]

    @classmethod
    def _envelope(cls, i: int, n: int) -> float:
        fade_n = int(cls.RATE * cls.FADE)
        return min(1.0, i / fade_n, (n - i) / fade_n)


if __name__ == "__main__":
    if Notification.should_play(sys.stdin):
        Notification.play()
