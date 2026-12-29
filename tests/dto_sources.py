from agentic_hooks.classifier import SourceFile

DTO = SourceFile(
    "m.py",
    "class Resources:\n    wood: int\n\n    def total(self) -> int:\n        return self.wood\n",
)
PLAIN = SourceFile("p.py", "class Plain:\n    wood: int\n")
VALIDATED = SourceFile(
    "v.py",
    "class V(BaseModel):\n    x: int\n\n"
    "    @model_validator(mode='after')\n"
    "    def check(self) -> 'V':\n        return self\n",
)
