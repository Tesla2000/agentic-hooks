import os
import re
from pathlib import Path

import nltk
from nltk.corpus import wordnet
from pydantic import BaseModel, ConfigDict, Field

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


def _default_directory() -> Path:
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd()))
    return project.resolve() / ".claude" / "cache" / "nltk_data"


class WordDictionary(BaseModel):
    """Looks single-word names up in WordNet, downloaded on first use."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    directory: Path = Field(default_factory=_default_directory)

    def accepts(self, name: str, *, verb: bool) -> bool | None:
        """Whether the word can be a verb, or else a noun.

        None when this cannot be told: the name has several words, the word is
        unknown, or the dictionary is unavailable. A verb must be in its base
        form, so ``remaining`` is not one; a noun may be plural.
        """
        words = _WORD.findall(name)
        if len(words) != 1 or not self._load():
            return None
        word = words[0].lower()
        verb_base = wordnet.morphy(word, "v")
        noun_base = wordnet.morphy(word, "n")
        if verb_base is None and noun_base is None:
            return None
        return verb_base == word if verb else noun_base is not None

    def _load(self) -> bool:
        if str(self.directory) not in nltk.data.path:
            nltk.data.path.append(str(self.directory))
        try:
            nltk.data.find("corpora/wordnet.zip")
        except LookupError:
            return bool(
                nltk.download("wordnet", download_dir=str(self.directory), quiet=True)
            )
        return True
