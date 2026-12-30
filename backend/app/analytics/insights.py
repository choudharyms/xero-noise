from __future__ import annotations
from typing import Any
import pandas as pd


def generate_insight_cards(df: pd.DataFrame) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    n_rows = len(df)
    if n_rows == 0:
        return cards
    # 1. Missing-data warnings (>= 10% missing)
    for col in df.columns:
        miss_pct = float(df[col].isna().mean() * 100)
        if miss_pct >= 10.0:
            cards.append({
                "kind": "missing_data",
                "severity": "warning" if miss_pct < 40 else "high",
                "title": f"High missingness in '{col}'",
                "summary": (
                    f"{miss_pct:.1f}% of rows "
                    f"({int(df[col].isna().sum())}/{n_rows}) are missing."
                ),
                "columns": [col],
            })
    # 2. Skewness & potential outliers on numeric columns
    num_cols = df.select_dtypes(include="number").columns.tolist()
    for col in num_cols:
        clean = df[col].dropna()
        if len(clean) >= 10:
            skew_val = clean.skew()
            if pd.notna(skew_val) and abs(float(skew_val)) >= 1.5:
                skew = float(skew_val)
                cards.append({
                    "kind": "skewed_distribution",
                    "severity": "info",
                    "title": f"Strongly skewed distribution in '{col}'",
                    "summary": (
                        f"Skewness is {skew:.2f}; "
                        f"median ({float(clean.median()):.2f}) differs from mean."
                    ),
                    "columns": [col],
                })
    # 3. Dominant category warning (>= 75% in one class)
    cat_cols = df.select_dtypes(
        include=["object", "string", "category", "bool"]
    ).columns.tolist()
    for col in cat_cols:
        vc = df[col].dropna().value_counts(normalize=True)
        if not vc.empty and float(vc.iloc[0]) >= 0.75:
            cards.append({
                "kind": "dominant_category",
                "severity": "info",
                "title": f"Dominant category in '{col}'",
                "summary": (
                    f"'{str(vc.index[0])}' accounts for "
                    f"{float(vc.iloc[0]) * 100:.1f}% of non-null rows."
                ),
                "columns": [col],
            })
    # 4. Strong numeric associations (|r| >= 0.7)
    if len(num_cols) >= 2:
        corr = df[num_cols].corr(method="pearson")
        for i in range(len(num_cols)):
            for j in range(i + 1, len(num_cols)):
                r = float(corr.iloc[i, j])
                if pd.notna(r) and abs(r) >= 0.7:
                    cards.append({
                        "kind": "strong_association",
                        "severity": "info",
                        "title": f"Strong correlation: '{num_cols[i]}' & '{num_cols[j]}'",
                        "summary": (
                            f"Pearson r = {r:.2f}. "
                            "Inspect scatter plot (association != causation)."
                        ),
                        "columns": [num_cols[i], num_cols[j]],
                    })
    return cards
