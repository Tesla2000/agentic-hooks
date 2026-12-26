import json
import os
from pathlib import Path

import pytest

from agentic_hooks.hooks.name_check._wordnet_index import WordNetIndex


@pytest.fixture
def wordnet(tmp_path: Path) -> Path:
    """A WordNet folder that knows one word, ``schedule``, as a noun only."""
    folder = tmp_path / ".claude" / "cache" / "nltk_data" / "corpora" / "wordnet"
    folder.mkdir(parents=True)
    (folder / "index.noun").write_text(" license header\nschedule n 1 0 00000002\n")
    (folder / "index.verb").write_text(" license header\nremain v 1 0 00000003\n")
    (folder / "noun.exc").write_text("")
    (folder / "verb.exc").write_text("")
    return folder


def test_an_unchanged_dictionary_is_answered_from_the_cache(
    tmp_path: Path, wordnet: Path
) -> None:
    assert WordNetIndex().classify("remain", verb=True) is True
    index = wordnet / "index.verb"
    before = index.stat()
    # Same size and modification time, different word: only the cache can know it.
    index.write_text(" license header\nxxxxxx v 1 0 00000003\n")
    os.utime(index, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert WordNetIndex().classify("remain", verb=True) is True


def test_a_changed_dictionary_is_read_again(tmp_path: Path, wordnet: Path) -> None:
    assert WordNetIndex().classify("remain", verb=True) is True
    (wordnet / "index.verb").write_text(" license header\nschedule v 1 0 00000004\n")
    # "remain" is gone from the new dictionary, so WordNet no longer knows it.
    assert WordNetIndex().classify("remain", verb=True) is None


def test_a_corrupt_cache_is_replaced(tmp_path: Path, wordnet: Path) -> None:
    assert WordNetIndex().classify("remain", verb=True) is True
    cache = tmp_path / ".claude" / "cache" / "nltk_data" / "wordnet-index" / "verb.json"
    cache.write_text("{not json")
    assert WordNetIndex().classify("remain", verb=True) is True
    assert isinstance(json.loads(cache.read_text(encoding="utf-8")), dict)


def test_an_unreadable_dictionary_answers_nothing(
    tmp_path: Path, wordnet: Path
) -> None:
    (wordnet / "index.verb").chmod(0)
    assert WordNetIndex().classify("remain", verb=True) is None


def test_an_unwritable_cache_still_answers(tmp_path: Path, wordnet: Path) -> None:
    # A file where the cache folder should be: nothing can be written there.
    (wordnet.parent.parent / "wordnet-index").write_text("not a folder")
    assert WordNetIndex().classify("remain", verb=True) is True
    assert WordNetIndex().classify("schedule", verb=False) is True
