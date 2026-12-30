import pandas as pd
from app.analytics.insights import generate_insight_cards
from app.analytics.stats_tests import (
    bonferroni_adjust,
    bootstrap_ci,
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
