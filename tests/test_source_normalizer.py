import ast

from source_normalizer import SourceNormalizer


class TestSourceNormalizer:
    @staticmethod
    def test_valid_source_parses_to_module() -> None:
        assert isinstance(SourceNormalizer.parse("x = 1\n"), ast.Module)

    @staticmethod
    def test_syntax_error_is_returned_as_value() -> None:
        assert isinstance(SourceNormalizer.parse("def ("), SyntaxError)

    @staticmethod
    def test_digest_is_stable_for_same_inputs() -> None:
        assert SourceNormalizer.digest("m", "x") == SourceNormalizer.digest(
            "m", "x"
        )

    @staticmethod
    def test_digest_changes_with_model_label() -> None:
        assert SourceNormalizer.digest("m1", "x") != SourceNormalizer.digest(
            "m2", "x"
        )
