#!/usr/bin/env python3
"""UserPromptSubmit hook: tell Claude which container path a host path maps to.

Inside the devcontainer the project is mounted at $CLAUDE_PROJECT_DIR
(default /workspace), so host paths pasted into a prompt do not exist.
For each absolute path in the prompt that is missing here, the longest
tail that exists under the project root is injected as context.

Runs with the system python3 outside the project venv, so it uses the
standard library only. Never blocks the prompt. The classes live in their
own modules next to this entry point.
"""

import sys

from context_hook import ContextHook

if __name__ == "__main__":
    sys.exit(ContextHook.run(sys.stdin))
