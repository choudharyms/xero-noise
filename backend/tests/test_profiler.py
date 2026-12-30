import pandas as pd
import pytest

from app.data_processing.profiler import profile_dataframe


def _col_by_name(profile: dict, name: str) -> dict:
    return next(c for c in profile["columns"] if c["name"] == name)


def test_profile_overview_quality_flags_and_stats():
    df = pd.DataFrame(
        {
            "const": ["A", "A", "A", "A", "A", "A"],
            "mixed": ["10", "10", "20", "bad", "oops", "n/a"],
            "amount": [10.0, 10.0, 11.0, 1000.0, None, None],
            "region": ["North", "North", "South", "East", "West", "North"],
        }
    )

    prof = profile_dataframe(df)
    ov = prof["overview"]

    assert ov["row_count"] == 6
    assert ov["column_count"] == 4
    assert ov["duplicate_rows"] == 1
    assert ov["missing_cells"] == 2
    assert ov["completeness_pct"] == pytest.approx(91.67, abs=0.01)
    assert "duplicate_rows:1" in ov["dataset_flags"]
    assert ov["sampled"] is False

    expected_score = round(91.67 - 0.5 * (100 / 6) - 2.0 - 3.0, 1)
    assert ov["quality_score"] == pytest.approx(expected_score, abs=0.1)

    const_col = _col_by_name(prof, "const")
    assert "constant_column" in const_col["flags"]

    mixed_col = _col_by_name(prof, "mixed")
    assert "mixed_types" in mixed_col["flags"]

    amt_col = _col_by_name(prof, "amount")
    assert "high_missingness" in amt_col["flags"]
    assert amt_col["numeric_stats"]["median"] == 10.5
    assert amt_col["numeric_stats"]["iqr_outlier_count"] == 1


def test_profile_flags_high_cardinality_categorical_and_identifier_and_dates():
    # 55 distinct categories each repeated 5 times (275 rows, ratio=0.2 <= 0.25 -> categorical)
    categories = [f"cat_{i}" for i in range(55) for _ in range(5)]
    ids = list(range(1, 276))
    dates = pd.date_range("2026-01-01", periods=275, freq="D")

    df = pd.DataFrame({"cat": categories, "id": ids, "created_at": dates})
    prof = profile_dataframe(df)

    cat_col = _col_by_name(prof, "cat")
    assert cat_col["inferred_type"] == "categorical"
    assert "high_cardinality" in cat_col["flags"]
    assert len(cat_col["categorical_stats"]["top_values"]) == 5

    id_col = _col_by_name(prof, "id")
    assert id_col["inferred_type"] == "identifier"
    assert "likely_identifier" in id_col["flags"]

    date_col = _col_by_name(prof, "created_at")
    assert date_col["inferred_type"] == "datetime"
    assert date_col["date_stats"]["span_days"] == 274


def test_profile_sets_sampled_flag_when_above_limit():
    df = pd.DataFrame({"x": list(range(30))})
    prof = profile_dataframe(df, exact_row_limit=10)

    assert prof["overview"]["row_count"] == 30
    assert prof["overview"]["sampled"] is True
