from __future__ import annotations
import math
from typing import Any
import numpy as np
import pandas as pd
from scipy import stats


def _require_columns(df: pd.DataFrame, columns: list[str]) -> None:
    missing = [col for col in columns if col not in df.columns]
    if missing:
        raise ValueError(f"Column(s) not found in dataset: {', '.join(missing)}.")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"Column '{column}' must be numeric.")


def _interpret_cohens_d(d: float) -> str:
    ad = abs(d)
    if ad < 0.2:
        return "negligible"
    if ad < 0.5:
        return "small"
    if ad < 0.8:
        return "medium"
    return "large"


def _cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return 0.0
    va, vb = np.var(a, ddof=1), np.var(b, ddof=1)
    pooled_sd = math.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
    return 0.0 if pooled_sd == 0 else float((np.mean(a) - np.mean(b)) / pooled_sd)


def run_two_group_test(
    df: pd.DataFrame, numeric_col: str, group_col: str, method: str = "auto"
) -> dict[str, Any]:
    _require_columns(df, [numeric_col, group_col])
    _require_numeric(df, numeric_col)
    sub = df[[numeric_col, group_col]].dropna()
    groups = sub[group_col].astype(str).unique().tolist()
    if len(groups) != 2:
        raise ValueError(f"Expected 2 groups in '{group_col}', found {len(groups)}.")
    g1_name, g2_name = groups[0], groups[1]
    a = sub.loc[sub[group_col].astype(str) == g1_name, numeric_col].astype(float).to_numpy()
    b = sub.loc[sub[group_col].astype(str) == g2_name, numeric_col].astype(float).to_numpy()
    if len(a) < 3 or len(b) < 3:
        raise ValueError("Each group needs at least 3 observations.")
    skew_a = abs(float(pd.Series(a).skew())) if len(a) > 2 else 0.0
    skew_b = abs(float(pd.Series(b).skew())) if len(b) > 2 else 0.0
    chosen = method
    if method == "auto":
        use_mw = skew_a > 1.0 or skew_b > 1.0 or min(len(a), len(b)) < 20
        chosen = "mannwhitney" if use_mw else "welch_t"
    if chosen == "welch_t":
        if np.var(a, ddof=1) == 0 and np.var(b, ddof=1) == 0:
            if np.mean(a) != np.mean(b):
                raise ValueError(
                    "Cannot run Welch's t-test when both groups have zero variance with different means."
                )
            stat, p_val = 0.0, 1.0
        else:
            stat, p_val = stats.ttest_ind(a, b, equal_var=False)
            if math.isnan(float(stat)) or math.isnan(float(p_val)):
                stat, p_val = 0.0, 1.0
        eff = _cohens_d(a, b)
        eff_name, eff_label = "cohens_d", _interpret_cohens_d(eff)
        test_label = "Welch's t-test"
    elif chosen == "mannwhitney":
        stat, p_val = stats.mannwhitneyu(a, b, alternative="two-sided")
        # Rank-biserial correlation: positive when first group (a) tends to exceed second (b)
        eff = float((2.0 * stat) / (len(a) * len(b)) - 1.0)
        eff_name, eff_label = "rank_biserial_r", _interpret_cohens_d(eff * 2)
        test_label = "Mann-Whitney U test"
    else:
        raise ValueError("method must be 'auto', 'welch_t', or 'mannwhitney'.")
    return {
        "test_name": test_label,
        "statistic": round(float(stat), 4),
        "p_value": round(float(p_val), 6),
        "significant_at_0_05": bool(p_val < 0.05),
        "effect_size": {"name": eff_name, "value": round(eff, 4), "magnitude": eff_label},
        "groups": {
            g1_name: {
                "n": int(len(a)),
                "mean": round(float(np.mean(a)), 4),
                "median": round(float(np.median(a)), 4),
            },
            g2_name: {
                "n": int(len(b)),
                "mean": round(float(np.mean(b)), 4),
                "median": round(float(np.median(b)), 4),
            },
        },
        "caveat": (
            "Statistical significance does not prove causality; "
            "inspect effect size and confounders."
        ),
    }


def run_anova_test(df: pd.DataFrame, numeric_col: str, group_col: str) -> dict[str, Any]:
    _require_columns(df, [numeric_col, group_col])
    _require_numeric(df, numeric_col)
    sub = df[[numeric_col, group_col]].dropna()
    grouped = [
        g[numeric_col].astype(float).to_numpy()
        for _, g in sub.groupby(group_col)
        if len(g) >= 2
    ]
    if len(grouped) < 2:
        raise ValueError("Need at least 2 groups with >= 2 rows each for ANOVA.")
    all_vals = np.concatenate(grouped)
    grand_mean = np.mean(all_vals)
    ss_between = sum(len(g) * (np.mean(g) - grand_mean) ** 2 for g in grouped)
    ss_total = float(np.sum((all_vals - grand_mean) ** 2))
    if ss_total == 0:
        f_stat, p_val, eta_sq = 0.0, 1.0, 0.0
    else:
        f_stat, p_val = stats.f_oneway(*grouped)
        if math.isnan(float(f_stat)) or math.isnan(float(p_val)):
            f_stat, p_val = 0.0, 1.0
        eta_sq = float(ss_between / ss_total)
    return {
        "test_name": "One-way ANOVA",
        "statistic": round(float(f_stat), 4),
        "p_value": round(float(p_val), 6),
        "significant_at_0_05": bool(p_val < 0.05),
        "effect_size": {"name": "eta_squared", "value": round(eta_sq, 4)},
        "group_count": len(grouped),
        "caveat": "ANOVA assumes roughly normal residuals and similar group variances.",
    }


def run_chi_square_test(df: pd.DataFrame, col_a: str, col_b: str) -> dict[str, Any]:
    _require_columns(df, [col_a, col_b])
    sub = df[[col_a, col_b]].dropna().astype(str)
    table = pd.crosstab(sub[col_a], sub[col_b])
    if table.shape[0] < 2 or table.shape[1] < 2:
        raise ValueError("Both columns need at least 2 distinct categories.")
    chi2, p_val, dof, expected = stats.chi2_contingency(table)
    n = int(table.to_numpy().sum())
    min_dim = min(table.shape[0] - 1, table.shape[1] - 1)
    cramers_v = 0.0 if (n == 0 or min_dim == 0) else math.sqrt(chi2 / (n * min_dim))
    low_expected = int((expected < 5).sum())
    warnings = []
    if low_expected > 0:
        warnings.append(
            f"{low_expected} cells have expected count < 5; p-value may be inaccurate."
        )
    return {
        "test_name": "Chi-square test of independence",
        "statistic": round(float(chi2), 4),
        "p_value": round(float(p_val), 6),
        "dof": int(dof),
        "significant_at_0_05": bool(p_val < 0.05),
        "effect_size": {"name": "cramers_v", "value": round(float(cramers_v), 4)},
        "assumption_warnings": warnings,
    }


def bootstrap_ci(
    series: pd.Series, stat: str = "mean", n_boot: int = 1000, ci: float = 0.95, seed: int = 42
) -> dict[str, Any]:
    if n_boot < 1:
        raise ValueError("n_boot must be at least 1.")
    if not (0.0 < ci < 1.0):
        raise ValueError("ci must be strictly between 0 and 1.")
    vals = series.dropna().astype(float).to_numpy()
    if len(vals) < 5:
        raise ValueError("Need at least 5 non-null values for bootstrap CI.")
    fn = np.mean if stat == "mean" else np.median if stat == "median" else None
    if fn is None:
        raise ValueError("stat must be 'mean' or 'median'.")
    rng = np.random.default_rng(seed)
    boots = [fn(rng.choice(vals, size=len(vals), replace=True)) for _ in range(n_boot)]
    alpha = (1.0 - ci) / 2.0
    low, high = np.quantile(boots, [alpha, 1.0 - alpha])
    return {
        "stat": stat, "estimate": round(float(fn(vals)), 4),
        "ci_level": ci, "ci_low": round(float(low), 4), "ci_high": round(float(high), 4),
    }


def bonferroni_adjust(p_values: list[float]) -> list[float]:
    for p in p_values:
        if not (0.0 <= p <= 1.0):
            raise ValueError("All p-values must be between 0 and 1.")
    m = len(p_values)
    return [round(min(1.0, p * m), 6) for p in p_values]
