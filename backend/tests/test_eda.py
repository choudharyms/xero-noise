import pandas as pd
import pytest
from app.analytics.eda import (
    bivariate_crosstab,
    bivariate_grouped_box,
    bivariate_scatter,
    correlation_matrix,
    time_series_trend,
    univariate_categorical,
    univariate_numeric,
)


@pytest.fixture
def sample_df() -> pd.DataFrame:
    return pd.DataFrame({
        "charges": [10.0, 20.0, 30.0, 40.0, 100.0, None],
        "tenure": [1, 2, 3, 4, 10, 5],
        "plan": ["Basic", "Basic", "Pro", "Enterprise", "Starter", None],
        "churn": ["No", "Yes", "No", "No", "Yes", "Yes"],
    })


def test_univariate_numeric_math_and_missing(sample_df: pd.DataFrame):
    res = univariate_numeric(sample_df, "charges")
    s = res["summary"]
    assert s["count"] == 5
    assert s["missing_count"] == 1
    assert s["mean"] == 40.0
    assert s["median"] == 30.0
    assert "data" in res["plotly_spec"]


def test_univariate_categorical_collapses_other(sample_df: pd.DataFrame):
    res = univariate_categorical(sample_df, "plan", top_n=2)
    labels = [row["plan"] for row in res["categories"]]
    assert res["truncated_to_top_n"] is True
    assert "Other" in labels


def test_correlation_excludes_self_pairs(sample_df: pd.DataFrame):
    res = correlation_matrix(sample_df, method="pearson")
    assert len(res["strong_pairs"]) == 1
    pair = res["strong_pairs"][0]
    assert pair["col_a"] != pair["col_b"]
    assert pair["correlation"] > 0.95


def test_crosstab_includes_percentages(sample_df: pd.DataFrame):
    res = bivariate_crosstab(sample_df, "plan", "churn")
    assert "(Missing)" in res["counts"]["Yes"]
    assert res["row_percentages"]["Yes"]["Enterprise"] == 0.0


def test_bivariate_scatter_and_numeric_validation(sample_df: pd.DataFrame):
    res = bivariate_scatter(sample_df, "tenure", "charges")
    assert res["total_pairs"] == 5
    assert res["pearson_r"] > 0.95
    assert "causation" in res["caveat"].lower()
    assert "data" in res["plotly_spec"]

    with pytest.raises(ValueError, match="must be numeric"):
        bivariate_scatter(sample_df, "plan", "charges")
    with pytest.raises(ValueError, match="must be numeric"):
        bivariate_scatter(sample_df, "tenure", "churn")


def test_bivariate_grouped_box_and_numeric_validation(sample_df: pd.DataFrame):
    res = bivariate_grouped_box(sample_df, "charges", "churn")
    assert set(res["groups_shown"]) == {"No", "Yes"}
    assert "data" in res["plotly_spec"]

    with pytest.raises(ValueError, match="must be numeric"):
        bivariate_grouped_box(sample_df, "plan", "churn")


def test_correlation_matrix_validates_explicit_columns(sample_df: pd.DataFrame):
    with pytest.raises(ValueError, match="must be numeric"):
        correlation_matrix(sample_df, columns=["tenure", "plan"])


def test_time_series_trend_and_numeric_validation():
    df = pd.DataFrame(
        {
            "dt": ["2026-01-05", "2026-01-20", "2026-02-10", "not-a-date"],
            "rev": [100.0, 50.0, 200.0, 10.0],
            "label": ["a", "b", "c", "d"],
        }
    )
    res = time_series_trend(df, "dt", "rev", freq="ME", window=2)
    assert res["invalid_dates_dropped"] == 1
    assert res["periods"] == 2
    assert "data" in res["plotly_spec"]

    with pytest.raises(ValueError, match="must be numeric"):
        time_series_trend(df, "dt", "label")
