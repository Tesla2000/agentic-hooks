import os
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
_FILE_NAMES = {"n": "noun", "v": "verb"}
_SUBSTITUTIONS = {
    "n": (
        ("s", ""),
        ("ses", "s"),
        ("ves", "f"),
        ("xes", "x"),
        ("zes", "z"),
        ("ches", "ch"),
        ("shes", "sh"),
        ("men", "man"),
        ("ies", "y"),
    ),
    "v": (
        ("s", ""),
        ("ies", "y"),
        ("es", "e"),
        ("es", ""),
        ("ed", "e"),
        ("ed", ""),
        ("ing", "e"),
        ("ing", ""),
    ),
}


def _default_directory() -> Path:
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd()))
    return project.resolve() / ".claude" / "cache" / "nltk_data"


class _PartOfSpeech(BaseModel):
    """The lemmas, exceptions and suffix rules of one part of speech in WordNet."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    lemmas: frozenset[str]
    exceptions: dict[str, tuple[str, ...]]
    substitutions: tuple[tuple[str, str], ...]


class WordNetIndex(BaseModel):
    """Looks single-word names up in the WordNet files under ``directory``.

    The index and exception files are read as plain text, which is much faster
    than loading WordNet through NLTK. A missing dictionary answers None for
    every name, so the classifier decides instead.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    directory: Path = Field(default_factory=_default_directory)
    _parts: dict[str, _PartOfSpeech] = PrivateAttr(default_factory=dict)

    def classify(self, name: str, *, verb: bool) -> bool | None:
        """Whether the word can be a verb, or else a noun.

        None when this cannot be told: the name has several words, the word is
        unknown, or the dictionary is unavailable. A verb must be in its base
        form, so ``remaining`` is not one; a noun may be plural.
        """
        words = _WORD.findall(name)
        nouns = self._load("n")
        verbs = self._load("v")
        if len(words) != 1 or nouns is None or verbs is None:
            return None
        word = words[0].lower()
        noun_bases = self._find_bases(word, nouns)
        verb_bases = self._find_bases(word, verbs)
        if not noun_bases and not verb_bases:
            return None
        return verb_bases[:1] == (word,) if verb else bool(noun_bases)

    def _find_bases(self, form: str, part: _PartOfSpeech) -> tuple[str, ...]:
        """The lemmas ``form`` can be the inflection of, first match first.

        Same as WordNet's morphy: an exception is used as is, otherwise the
        suffix rules are applied once. The form itself is tried first.
        """
        if form in part.exceptions:
            inflected = part.exceptions[form]
        else:
            inflected = tuple(
                form[: -len(old)] + new
                for old, new in part.substitutions
                if form.endswith(old)
            )
        candidates = dict.fromkeys((form, *inflected))
        return tuple(candidate for candidate in candidates if candidate in part.lemmas)

    def _load(self, pos: str) -> _PartOfSpeech | None:
        if pos not in self._parts:
            loaded = self._read(pos)
            if loaded is None:
                return None
            self._parts[pos] = loaded
        return self._parts[pos]

    def _read(self, pos: str) -> _PartOfSpeech | None:
        name = _FILE_NAMES[pos]
        wordnet = self.directory / "corpora" / "wordnet"
        try:
            index = (wordnet / f"index.{name}").read_text(encoding="utf-8")
            exceptions = (wordnet / f"{name}.exc").read_text(encoding="utf-8")
        except OSError:
            return None
        return _PartOfSpeech(
            lemmas=frozenset(
                line.split()[0]
                for line in index.splitlines()
                if line and not line.startswith(" ")
            ),
            exceptions={
                terms[0]: tuple(terms[1:])
                for terms in map(str.split, exceptions.splitlines())
                if terms
            },
            substitutions=_SUBSTITUTIONS[pos],
        )
