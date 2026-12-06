from claude_code_payloads import Payload
from pydantic import TypeAdapter

from tests import payloads


def test_every_builder_produces_a_payload_the_runner_accepts() -> None:
    adapter: TypeAdapter[Payload] = TypeAdapter(Payload)
    built = (
        payloads.stop(background_tasks=(payloads.shell_task(),)),
        payloads.prompt("hi"),
        payloads.notification(),
        payloads.write("a.py", ""),
        payloads.edit("a.py", "a", "b"),
        payloads.multi_edit("a.py", (("a", "b", False),)),
        payloads.notebook_edit("a.ipynb"),
    )
    for payload in built:
        assert adapter.validate_json(payload.model_dump_json()) == payload
