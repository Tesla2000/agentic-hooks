"""The file an edit payload targets and the text it would leave behind.

The payload models come from ``claude_code_payloads`` and carry no logic; the
edit hooks' view of them lives here.
"""

from pathlib import Path

from claude_code_payloads.edit import EditInput, EditPayload
from claude_code_payloads.multi_edit import MultiEditPayload, Replacement
from claude_code_payloads.notebook_edit import NotebookEditInput, NotebookEditPayload
from claude_code_payloads.write import WriteInput, WritePayload
from pydantic import BaseModel, ConfigDict

AnyEditPayload = EditPayload | WritePayload | MultiEditPayload | NotebookEditPayload


class EditPreview(BaseModel):
    """Path and resulting source of one file edit."""

    model_config = ConfigDict(frozen=True)

    payload: AnyEditPayload

    @property
    def path(self) -> Path:
        tool = self.payload.tool_input
        if isinstance(tool, NotebookEditInput):
            return Path(tool.notebook_path)
        return Path(tool.file_path)

    def build_resulting_source(self, current: str | None) -> str:
        """File text after the edit, given its current text (None when missing).

        Empty when the edit cannot apply, and for notebooks, which are not
        Python source.
        """
        tool = self.payload.tool_input
        if isinstance(tool, WriteInput):
            return tool.content
        if current is None or isinstance(tool, NotebookEditInput):
            return ""
        edits = (
            (
                Replacement(
                    old_string=tool.old_string,
                    new_string=tool.new_string,
                    replace_all=tool.replace_all,
                ),
            )
            if isinstance(tool, EditInput)
            else tool.edits
        )
        for edit in edits:
            if edit.old_string not in current:
                return ""
            current = current.replace(
                edit.old_string, edit.new_string, -1 if edit.replace_all else 1
            )
        return current
