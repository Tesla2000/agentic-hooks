#!/usr/bin/env python3
"""PostToolUse hook: remember which files this session edited.

The list feeds the Stop gates (see stop_precommit.py). Runs with the system
python3 outside the project venv, so it uses the standard library only.
"""

import sys

from guard_file_edits import EditRequest
from stop_gate import StopGate


class EditRecorder:
    @staticmethod
    def run() -> int:
        request = EditRequest.read(sys.stdin)
        if request is not None:
            StopGate.record_edit(request.session_id, request.file_path)
        return 0


if __name__ == "__main__":
    sys.exit(EditRecorder.run())
