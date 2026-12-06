from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier.model_provider import ModelProvider, Probability


class ClassVerdicts(BaseModel):
    """Each field is a yes/no verdict, and its description says what counts as a yes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    data: Probability = Field(
        description=(
            "A data class (DTO): a value holder whose main content is its "
            "fields, such as a model of a game entity, a resource amount, "
            "a record or a config. Its methods only read or derive values "
            "from its own fields. Not a data class: a class whose main "
            "purpose is logic, such as state machines and queues that "
            "decide, schedule, complete or transition things, classes whose "
            "methods return changed copies of state, parsers, validators of "
            "outside input, coordinators, I/O, and test classes. Holding "
            "fields does not make a class data when its methods do the work."
        )
    )


class ClassCriteria(ModelProvider[ClassVerdicts]):
    def get_model(self) -> type[ClassVerdicts]:
        return ClassVerdicts
