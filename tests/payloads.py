"""Builders for the hook payloads the tests feed to hooks."""

from pathlib import Path
from typing import Literal

from claude_code_payloads import Effort, HookPayload
from claude_code_payloads.ask_user_question import AskUserQuestionPayload
from claude_code_payloads.edit import EditPayload
from claude_code_payloads.multi_edit import MultiEditPayload
from claude_code_payloads.notebook_edit import NotebookEditPayload
from claude_code_payloads.notification import NotificationPayload
from claude_code_payloads.prompt import PromptPayload
from claude_code_payloads.stop import StopPayload
from claude_code_payloads.stop.task import BackgroundTask, ShellTask, TaskType
from claude_code_payloads.write import WritePayload
from pydantic import BaseModel, ConfigDict

TRANSCRIPT = "/nonexistent/transcript.jsonl"


class _Common(BaseModel):
    """The fields every payload carries."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: str
    transcript_path: str
    cwd: str = "/"
    prompt_id: str = "prompt"
    scratchpad_dir: str = "/tmp/scratch"


class _PreToolUse(BaseModel):
    """The fields every PreToolUse payload carries, apart from its tool."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    hook_event_name: Literal["PreToolUse"] = "PreToolUse"
    permission_mode: str = "default"
    tool_use_id: str = "tool"
    effort: Effort = Effort(level="high")


def _common(session_id: str, transcript: str | Path) -> _Common:
    return _Common(session_id=session_id, transcript_path=str(transcript))


def stop(
    session_id: str = "s1",
    transcript: str | Path = TRANSCRIPT,
    background_tasks: tuple[BackgroundTask, ...] = (),
    last_message: str | None = None,
    stop_hook_active: bool = False,
) -> StopPayload:
    return StopPayload.model_validate(
        {
            **_common(session_id, transcript).model_dump(),
            "hook_event_name": "Stop",
            "permission_mode": "default",
            "stop_hook_active": stop_hook_active,
            "last_assistant_message": last_message,
            "background_tasks": background_tasks,
            "session_crons": (),
            "effort": {"level": "high"},
        }
    )


def shell_task() -> ShellTask:
    return ShellTask(
        id="1",
        status="running",
        description=None,
        type=TaskType.SHELL,
        command="sleep 100",
    )


def prompt(
    text: str, session_id: str = "s1", transcript: str | Path = TRANSCRIPT
) -> PromptPayload:
    return PromptPayload.model_validate(
        {
            **_common(session_id, transcript).model_dump(),
            "hook_event_name": "UserPromptSubmit",
            "permission_mode": "default",
            "prompt": text,
            "session_title": None,
        }
    )


def notification(session_id: str = "s1") -> NotificationPayload:
    return NotificationPayload.model_validate(
        {
            **_common(session_id, TRANSCRIPT).model_dump(),
            "hook_event_name": "Notification",
            "message": "waiting",
            "notification_type": "idle",
        }
    )


def write(
    path: str | Path,
    content: str,
    session_id: str = "s1",
    transcript: str | Path = TRANSCRIPT,
) -> WritePayload:
    return WritePayload.model_validate(
        {
            **_common(session_id, transcript).model_dump(),
            **_PreToolUse().model_dump(),
            "tool_name": "Write",
            "tool_input": {"file_path": str(path), "content": content},
        }
    )


def edit(
    path: str | Path,
    old: str,
    new: str,
    replace_all: bool = False,
    session_id: str = "s1",
) -> EditPayload:
    return EditPayload.model_validate(
        {
            **_common(session_id, TRANSCRIPT).model_dump(),
            **_PreToolUse().model_dump(),
            "tool_name": "Edit",
            "tool_input": {
                "file_path": str(path),
                "old_string": old,
                "new_string": new,
                "replace_all": replace_all,
            },
        }
    )


def multi_edit(
    path: str | Path, edits: tuple[tuple[str, str, bool], ...]
) -> MultiEditPayload:
    return MultiEditPayload.model_validate(
        {
            **_common("s1", TRANSCRIPT).model_dump(),
            **_PreToolUse().model_dump(),
            "tool_name": "MultiEdit",
            "tool_input": {
                "file_path": str(path),
                "edits": [
                    {"old_string": old, "new_string": new, "replace_all": every}
                    for old, new, every in edits
                ],
            },
        }
    )


def notebook_edit(path: str | Path) -> NotebookEditPayload:
    return NotebookEditPayload.model_validate(
        {
            **_common("s1", TRANSCRIPT).model_dump(),
            **_PreToolUse().model_dump(),
            "tool_name": "NotebookEdit",
            "tool_input": {
                "notebook_path": str(path),
                "new_source": "x = 1",
                "cell_id": None,
                "cell_type": None,
                "edit_mode": None,
            },
        }
    )


def ask_user_question(
    question: str, label: str, session_id: str = "s1"
) -> AskUserQuestionPayload:
    return AskUserQuestionPayload.model_validate(
        {
            **_common(session_id, TRANSCRIPT).model_dump(),
            **_PreToolUse().model_dump(),
            "tool_name": "AskUserQuestion",
            "tool_input": {
                "questions": [
                    {
                        "question": question,
                        "header": "Q",
                        "options": [{"label": label, "description": None}],
                        "multiSelect": False,
                    }
                ]
            },
        }
    )


def any_payload() -> HookPayload:
    return notification()
