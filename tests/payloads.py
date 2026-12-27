"""Builders for the hook payloads the tests feed to hooks."""

from pathlib import Path

from claude_code_payloads import HookPayload
from claude_code_payloads.ask_user_question import AskUserQuestionPayload
from claude_code_payloads.edit import EditPayload
from claude_code_payloads.multi_edit import MultiEditPayload
from claude_code_payloads.notebook_edit import NotebookEditPayload
from claude_code_payloads.notification import NotificationPayload
from claude_code_payloads.prompt import PromptPayload
from claude_code_payloads.stop import StopPayload
from claude_code_payloads.write import WritePayload

TRANSCRIPT = "/nonexistent/transcript.jsonl"


def _common(session_id: str, transcript: str | Path) -> dict[str, object]:
    return {
        "session_id": session_id,
        "transcript_path": str(transcript),
        "cwd": "/",
        "prompt_id": "prompt",
        "scratchpad_dir": "/tmp/scratch",
    }


def _pre_tool_use(
    tool_name: str,
    tool_input: dict[str, object],
    session_id: str,
    transcript: str | Path,
) -> dict[str, object]:
    return {
        **_common(session_id, transcript),
        "hook_event_name": "PreToolUse",
        "permission_mode": "default",
        "tool_use_id": "tool",
        "effort": {"level": "high"},
        "tool_name": tool_name,
        "tool_input": tool_input,
    }


def stop(
    session_id: str = "s1",
    transcript: str | Path = TRANSCRIPT,
    background_tasks: tuple[dict[str, object], ...] = (),
    last_message: str | None = None,
    stop_hook_active: bool = False,
) -> StopPayload:
    return StopPayload.model_validate(
        {
            **_common(session_id, transcript),
            "hook_event_name": "Stop",
            "permission_mode": "default",
            "stop_hook_active": stop_hook_active,
            "last_assistant_message": last_message,
            "background_tasks": background_tasks,
            "session_crons": (),
            "effort": {"level": "high"},
        }
    )


def shell_task() -> dict[str, object]:
    return {
        "id": "1",
        "status": "running",
        "description": None,
        "type": "shell",
        "command": "sleep 100",
    }


def prompt(
    text: str, session_id: str = "s1", transcript: str | Path = TRANSCRIPT
) -> PromptPayload:
    return PromptPayload.model_validate(
        {
            **_common(session_id, transcript),
            "hook_event_name": "UserPromptSubmit",
            "permission_mode": "default",
            "prompt": text,
            "session_title": None,
        }
    )


def notification(session_id: str = "s1") -> NotificationPayload:
    return NotificationPayload.model_validate(
        {
            **_common(session_id, TRANSCRIPT),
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
        _pre_tool_use(
            "Write",
            {"file_path": str(path), "content": content},
            session_id,
            transcript,
        )
    )


def edit(
    path: str | Path,
    old: str,
    new: str,
    replace_all: bool = False,
    session_id: str = "s1",
) -> EditPayload:
    return EditPayload.model_validate(
        _pre_tool_use(
            "Edit",
            {
                "file_path": str(path),
                "old_string": old,
                "new_string": new,
                "replace_all": replace_all,
            },
            session_id,
            TRANSCRIPT,
        )
    )


def multi_edit(
    path: str | Path, edits: tuple[tuple[str, str, bool], ...]
) -> MultiEditPayload:
    return MultiEditPayload.model_validate(
        _pre_tool_use(
            "MultiEdit",
            {
                "file_path": str(path),
                "edits": [
                    {"old_string": old, "new_string": new, "replace_all": every}
                    for old, new, every in edits
                ],
            },
            "s1",
            TRANSCRIPT,
        )
    )


def notebook_edit(path: str | Path) -> NotebookEditPayload:
    return NotebookEditPayload.model_validate(
        _pre_tool_use(
            "NotebookEdit",
            {
                "notebook_path": str(path),
                "new_source": "x = 1",
                "cell_id": None,
                "cell_type": None,
                "edit_mode": None,
            },
            "s1",
            TRANSCRIPT,
        )
    )


def ask_user_question(
    question: str, label: str, session_id: str = "s1"
) -> AskUserQuestionPayload:
    return AskUserQuestionPayload.model_validate(
        _pre_tool_use(
            "AskUserQuestion",
            {
                "questions": [
                    {
                        "question": question,
                        "header": "Q",
                        "options": [{"label": label, "description": None}],
                        "multiSelect": False,
                    }
                ]
            },
            session_id,
            TRANSCRIPT,
        )
    )


def any_payload() -> HookPayload:
    return notification()
