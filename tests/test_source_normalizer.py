from agentic_hooks.classifier.cache._source_normalizer import SourceNormalizer


def test_formatting_and_comments_do_not_matter() -> None:
    plain = "x = 1\n"
    noisy = "x   =   1  # comment\n\n\n"
    assert SourceNormalizer().normalize(noisy) == SourceNormalizer().normalize(plain)


def test_different_code_stays_different() -> None:
    assert SourceNormalizer().normalize("x = 1") != SourceNormalizer().normalize(
        "x = 2"
    )


def test_source_that_does_not_parse_is_returned_unchanged() -> None:
    assert SourceNormalizer().normalize("class (:") == "class (:"


def test_source_with_null_bytes_is_returned_unchanged() -> None:
    assert SourceNormalizer().normalize("x = 1\0") == "x = 1\0"
