"""A local server that speaks the OpenAI chat-completions wire format."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Self

from pydantic import BaseModel, ConfigDict


class _Message(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    role: str
    content: str | None
    refusal: str | None


class _Choice(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    index: int
    finish_reason: str
    message: _Message


class _Usage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class _Completion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    object: str
    created: int
    model: str
    choices: tuple[_Choice, ...]
    usage: _Usage


class _ErrorDetail(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    message: str
    type: str
    code: str


class _ErrorBody(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    error: _ErrorDetail


class ChatServer:
    """Answers every chat completion with one canned reply and records the requests."""

    def __init__(self) -> None:
        self.requests: list[dict[str, object]] = []
        self.headers: list[dict[str, str]] = []
        self.content: str | None = "{}"
        self.refusal: str | None = None
        self.status = 200
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                outer.requests.append(json.loads(self.rfile.read(length)))
                outer.headers.append({k.lower(): v for k, v in self.headers.items()})
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                body = outer._render_body().model_dump()
                self.wfile.write(json.dumps(body).encode())

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, args=(0.01,), daemon=True
        )

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}/v1"

    def reply(
        self, answers: dict[str, bool] | None = None, refusal: str | None = None
    ) -> None:
        self.content = None if answers is None else json.dumps(answers)
        self.refusal = refusal

    def _render_body(self) -> _Completion | _ErrorBody:
        if self.status != 200:
            return _ErrorBody(
                error=_ErrorDetail(message="server said no", type="x", code="x")
            )
        return _Completion(
            id="chatcmpl-1",
            object="chat.completion",
            created=0,
            model="test-model",
            choices=(
                _Choice(
                    index=0,
                    finish_reason="stop",
                    message=_Message(
                        role="assistant", content=self.content, refusal=self.refusal
                    ),
                ),
            ),
            usage=_Usage(prompt_tokens=1, completion_tokens=1, total_tokens=2),
        )

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()
