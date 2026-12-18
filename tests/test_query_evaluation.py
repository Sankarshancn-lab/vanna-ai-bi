"""Verify that the evaluation comparator does not falsely credit results."""

import pytest

from src.query_evaluation import load_cases, results_match
from src.sql_security import QueryResult, SQLiteValue


def result(
    rows: tuple[tuple[SQLiteValue, ...], ...],
    *,
    columns: tuple[str, ...] = ("a", "b"),
    truncated: bool = False,
) -> QueryResult:
    return QueryResult(columns, rows, truncated, 0.0)


@pytest.mark.parametrize("ordered", [True, False])
def test_numeric_tolerance_and_aliases(ordered: bool) -> None:
    expected = result((("West", 10.1234567),))
    actual = result((("West", 10.1234568),), columns=("region", "sales"))
    assert results_match(actual, expected, ordered=ordered)


def test_unordered_rows() -> None:
    reference = result((("West", 10), ("East", 20)))
    actual = result((("East", 20.0), ("West", 10)))
    assert results_match(actual, reference, ordered=False)
    assert not results_match(actual, reference, ordered=True)


def test_duplicate_rows_not_ignored() -> None:
    expected = result((("West", 10), ("East", 20)))
    actual = result((("West", 10), ("West", 10)))
    assert not results_match(actual, expected, ordered=False)


def test_wrong_value() -> None:
    expected = result((("West", 10.0),))
    actual = result((("West", 11.0),))
    assert not results_match(actual, expected, ordered=True)


def test_truncation_is_failure() -> None:
    expected = result((("West", 10),))
    actual = result((("West", 10),), truncated=True)
    assert not results_match(actual, expected, ordered=True)


def test_wrong_column_count() -> None:
    expected = result((("West", 10),))
    actual = result(((10,),), columns=("sales",))
    assert not results_match(actual, expected, ordered=True)


def test_null_and_text_not_numeric_zero() -> None:
    expected = result((("West", 0),))
    assert not results_match(result((("West", None),)), expected, ordered=True)
    assert not results_match(result((("West", "0"),)), expected, ordered=True)


def test_integer_counts_exact() -> None:
    expected = result((("West", 100),))
    assert not results_match(result((("West", 100.001),)), expected, ordered=True)


def test_evaluation_cases_are_valid() -> None:
    cases = load_cases(())
    assert len(cases) == 10
    assert len({case.id for case in cases}) == 10


def test_training_question_overlap_rejected() -> None:
    cases = load_cases(())
    examples = ((cases[0].question.upper(), "SELECT * FROM order_items"),)
    with pytest.raises(ValueError, match="training overlap"):
        load_cases(examples)


def test_training_sql_overlap_rejected() -> None:
    cases = load_cases(())
    examples = (("Previously asked question", cases[0].reference_sql + ";"),)
    with pytest.raises(ValueError, match="training overlap"):
        load_cases(examples)
