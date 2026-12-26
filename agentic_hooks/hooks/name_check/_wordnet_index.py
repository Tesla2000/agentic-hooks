import os
import re
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError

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


class _Fingerprint(BaseModel):
    """The size and modification time of the two files a part of speech was read from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    index_size: int
    index_mtime_ns: int
    exceptions_size: int
    exceptions_mtime_ns: int

    @classmethod
    def measure(cls, index: Path, exceptions: Path) -> Self:
        index_stat = index.stat()
        exceptions_stat = exceptions.stat()
        return cls(
            index_size=index_stat.st_size,
            index_mtime_ns=index_stat.st_mtime_ns,
            exceptions_size=exceptions_stat.st_size,
            exceptions_mtime_ns=exceptions_stat.st_mtime_ns,
        )


class _CachedPart(BaseModel):
    """A parsed part of speech, with the fingerprint of the files it came from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    fingerprint: _Fingerprint
    part: _PartOfSpeech


class WordNetIndex(BaseModel):
    """Looks single-word names up in the WordNet files under ``directory``.

    The index and exception files are read as plain text, which is much faster
    than loading WordNet through NLTK. The parsed result is kept as JSON under
    ``wordnet-index``, and reused while those files are unchanged; reading the
    JSON is several times faster than parsing the text. A missing dictionary
    answers None for every name, so the classifier decides instead.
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
        index_path = wordnet / f"index.{name}"
        exceptions_path = wordnet / f"{name}.exc"
        try:
            fingerprint = _Fingerprint.measure(index_path, exceptions_path)
        except OSError:
            return None
        cached = self._read_cache(pos, fingerprint)
        if cached is not None:
            return cached
        try:
            index = index_path.read_text(encoding="utf-8")
            exceptions = exceptions_path.read_text(encoding="utf-8")
        except OSError:
            return None
        part = _PartOfSpeech(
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
        self._write_cache(pos, _CachedPart(fingerprint=fingerprint, part=part))
        return part

    def _read_cache(self, pos: str, fingerprint: _Fingerprint) -> _PartOfSpeech | None:
        """The cached part of speech, when it was read from files with this fingerprint.

        A cache that is missing, unreadable or not valid JSON is simply not used.
        """
        try:
            text = self._locate_cache(pos).read_text(encoding="utf-8")
            cached = _CachedPart.model_validate_json(text)
        except (OSError, ValidationError):
            return None
        return cached.part if cached.fingerprint == fingerprint else None

    def _write_cache(self, pos: str, entry: _CachedPart) -> None:
        """Best effort: when the cache cannot be written, the text is read again next time.

        Written beside the target and renamed into place, so a parallel run never
        reads half a file. The name carries the process id, so runs do not collide.
        """
        path = self._locate_cache(pos)
        temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(entry.model_dump_json(), encoding="utf-8")
            os.replace(temp, path)
        except OSError:
            return

    def _locate_cache(self, pos: str) -> Path:
        return self.directory / "wordnet-index" / f"{_FILE_NAMES[pos]}.json"
