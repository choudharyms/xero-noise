import pandas as pd
import pytest
from app.analytics.eda import (
    bivariate_crosstab,
    correlation_matrix,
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
