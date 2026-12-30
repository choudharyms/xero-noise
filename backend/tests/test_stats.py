import math
import pandas as pd
import pytest
from app.analytics.insights import generate_insight_cards
from app.analytics.stats_tests import (
    bonferroni_adjust,
    bootstrap_ci,
    run_anova_test,
    run_chi_square_test,
    run_two_group_test,
)


def test_two_group_detects_clear_difference():
    df = pd.DataFrame({
        "spend": [10, 12, 11, 13, 10, 90, 95, 92, 88, 91],
        "group": ["A"] * 5 + ["B"] * 5,
    })
    res = run_two_group_test(df, "spend", "group", method="welch_t")
    assert res["significant_at_0_05"] is True
    assert res["p_value"] < 0.001
    assert abs(res["effect_size"]["value"]) > 0.8


def test_chi_square_warns_on_low_expected_counts():
    df = pd.DataFrame({
        "plan": ["A", "A", "B", "B", "C", "C"],
        "churn": ["Yes", "No", "Yes", "No", "Yes", "No"],
    })
    res = run_chi_square_test(df, "plan", "churn")
    assert len(res["assumption_warnings"]) > 0


def test_bootstrap_ci_is_deterministic():
    s = pd.Series([10, 20, 30, 40, 50, 60])
    r1 = bootstrap_ci(s, stat="mean", seed=42)
    r2 = bootstrap_ci(s, stat="mean", seed=42)
    assert r1 == r2
    assert r1["ci_low"] < r1["estimate"] < r1["ci_high"]


def test_bonferroni_and_insights():
    assert bonferroni_adjust([0.02, 0.3]) == [0.04, 0.6]
    df = pd.DataFrame({
        "a": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
        "b": [2, 4, 6, 8, 10, 12, 14, 16, 18, 20],
        "c": [1, None, None, None, None, 2, 3, 4, 5, 6],
    })
    kinds = {c["kind"] for c in generate_insight_cards(df)}
    assert "missing_data" in kinds
    assert "strong_association" in kinds


def test_two_group_mannwhitney_auto_and_constant_guard():
    df = pd.DataFrame({
        "spend": [90, 95, 92, 88, 91, 10, 12, 11, 13, 10],
        "group": ["A"] * 5 + ["B"] * 5,
    })
    res = run_two_group_test(df, "spend", "group", method="mannwhitney")
    assert res["significant_at_0_05"] is True
    assert res["effect_size"]["name"] == "rank_biserial_r"
    assert res["effect_size"]["value"] > 0.8

    auto_res = run_two_group_test(df, "spend", "group", method="auto")
    assert auto_res["test_name"] == "Mann-Whitney U test"

    const_df = pd.DataFrame({
        "spend": [5.0] * 6,
        "group": ["A"] * 3 + ["B"] * 3,
    })
    const_res = run_two_group_test(const_df, "spend", "group", method="welch_t")
    assert not math.isnan(const_res["statistic"])
    assert const_res["p_value"] == 1.0


def test_anova_detects_differences_and_guards_constant():
    df = pd.DataFrame({
        "score": [10, 11, 12, 50, 52, 48, 90, 91, 89],
        "tier": ["low"] * 3 + ["mid"] * 3 + ["high"] * 3,
    })
    res = run_anova_test(df, "score", "tier")
    assert res["significant_at_0_05"] is True
    assert res["group_count"] == 3
    assert res["effect_size"]["value"] > 0.9

    const_df = pd.DataFrame({
        "score": [10.0] * 6,
        "tier": ["a"] * 2 + ["b"] * 2 + ["c"] * 2,
    })
    const_res = run_anova_test(const_df, "score", "tier")
    assert const_res["statistic"] == 0.0
    assert const_res["p_value"] == 1.0


def test_insights_detects_dominant_string_category_and_skew():
    df = pd.DataFrame({
        "plan": ["Basic"] * 9 + ["Pro"],
        "spend": [1, 1, 2, 2, 2, 3, 3, 4, 5, 100],
    })
    kinds = {c["kind"] for c in generate_insight_cards(df)}
    assert "dominant_category" in kinds
    assert "skewed_distribution" in kinds


def test_stats_validation_errors():
    df = pd.DataFrame({"x": [1, 2, 3, 4, 5, 6], "g": ["a", "a", "a", "b", "b", "b"]})
    with pytest.raises(ValueError, match="not found"):
        run_two_group_test(df, "missing", "g")
    with pytest.raises(ValueError, match="ci"):
        bootstrap_ci(df["x"], ci=1.5)
    with pytest.raises(ValueError, match="p-values"):
        bonferroni_adjust([-0.1, 0.2])
