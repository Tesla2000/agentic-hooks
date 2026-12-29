from pydantic import BaseModel, ConfigDict

from agentic_hooks.classifier._luna import LunaClassifier
from agentic_hooks.classifier.cache.mysql import MysqlCache

CONFIGURED_ARGUMENTS: dict[str, object] = {
    "classifier": {
        "type": "luna",
        "model": "gpt-6-luna",
        "api_key": "secret",  # pragma: allowlist secret
    },
    "cache": {"type": "mysql", "connector": {"host": "db.example"}},
}


class ConfiguredClassifiers(BaseModel):
    """Checks that a classifier was built from ``CONFIGURED_ARGUMENTS``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    def assert_configured(self, classifier: object) -> None:
        assert isinstance(classifier, LunaClassifier)
        assert classifier.model == "gpt-6-luna"
        assert isinstance(classifier.cache, MysqlCache)
        assert classifier.cache.connector.host == "db.example"
