import pandas as pd
import pytest

from app.data_processing.cleaner import (
    CleaningOperationError,
    apply_cleaning_pipeline,
    apply_cleaning_step,
    sanitize_for_csv_export,
)


def test_impute_missing_is_immutable_and_supports_strategies():
    orig = pd.DataFrame({"price": [10.0, None, 30.0], "tier": ["A", None, "A"]})

    med_res = apply_cleaning_step(
        orig, "impute_missing", {"column": "price", "strategy": "median"}
    )
    assert orig["price"].isna().sum() == 1
    assert med_res["df"]["price"].iloc[1] == 20.0
    assert med_res["preview"]["nulls_before"] == 2
    assert med_res["preview"]["nulls_after"] == 1

    mean_res = apply_cleaning_step(
        orig, "impute_missing", {"column": "price", "strategy": "mean"}
    )
    assert mean_res["df"]["price"].iloc[1] == 20.0

    mode_res = apply_cleaning_step(
        orig, "impute_missing", {"column": "tier", "strategy": "mode"}
    )
    assert mode_res["df"]["tier"].iloc[1] == "A"

    const_res = apply_cleaning_step(
        orig,
        "impute_missing",
        {"column": "tier", "strategy": "constant", "fill_value": "Unknown"},
    )
    assert const_res["df"]["tier"].iloc[1] == "Unknown"


def test_drop_missing_rows_and_drop_columns():
    df = pd.DataFrame({"a": [1, None, 3], "b": [10, 20, 30], "tmp": ["x", "y", "z"]})

    r1 = apply_cleaning_step(df, "drop_missing_rows", {"columns": ["a"]})
    assert len(r1["df"]) == 2

    r2 = apply_cleaning_step(df, "drop_columns", {"columns": ["tmp"]})
    assert "tmp" not in r2["df"].columns
    assert list(r2["df"].columns) == ["a", "b"]


def test_flag_outliers_never_deletes_rows():
    df = pd.DataFrame({"val": [10, 11, 12, 13, 12, 11, 500]})

    iqr_res = apply_cleaning_step(df, "flag_outliers", {"column": "val", "method": "iqr"})
    assert len(iqr_res["df"]) == len(df)
    assert bool(iqr_res["df"]["val_is_outlier"].iloc[-1]) is True
    assert bool(iqr_res["df"]["val_is_outlier"].iloc[0]) is False

    # Constant std=0 must not divide by zero in zscore mode
    const_df = pd.DataFrame({"val": [5.0, 5.0, 5.0]})
    z_res = apply_cleaning_step(
        const_df, "flag_outliers", {"column": "val", "method": "zscore"}
    )
    assert z_res["df"]["val_is_outlier"].sum() == 0


def test_cast_type_and_trim_text():
    df = pd.DataFrame(
        {
            "flag": [" YES ", "no", "bad"],
            "num": ["10", "bad", "20"],
            "city": ["  delhi ", "MUMBAI", None],
        }
    )

    r_bool = apply_cleaning_step(
        df, "cast_type", {"column": "flag", "target_type": "boolean"}
    )
    assert bool(r_bool["df"]["flag"].iloc[0]) is True
    assert bool(r_bool["df"]["flag"].iloc[1]) is False
    assert pd.isna(r_bool["df"]["flag"].iloc[2])
    assert "1 values coerced to null" in r_bool["log_entry"]["summary"]

    r_int = apply_cleaning_step(
        df, "cast_type", {"column": "num", "target_type": "integer"}
    )
    assert r_int["df"]["num"].iloc[0] == 10
    assert pd.isna(r_int["df"]["num"].iloc[1])

    r_trim = apply_cleaning_step(
        df, "trim_text", {"column": "city", "case": "title"}
    )
    assert r_trim["df"]["city"].iloc[0] == "Delhi"
    assert r_trim["df"]["city"].iloc[1] == "Mumbai"


def test_cleaning_pipeline_replays_steps_in_order():
    df = pd.DataFrame({"id": [1, 1, 2], "val": [10.0, 10.0, None]})
    out = apply_cleaning_pipeline(
        df,
        [
            {"operation": "drop_duplicates", "params": {"subset": ["id"]}},
            {"operation": "impute_missing", "params": {"column": "val", "strategy": "mean"}},
        ],
    )
    assert len(out["df"]) == 2
    assert out["df"]["val"].iloc[1] == 10.0
    assert len(out["history"]) == 2


def test_sanitize_for_csv_export_neutralizes_formula_injection():
    df = pd.DataFrame(
        {
            "note": ["=1+1", "+cmd", "-2+3", "@SUM(A1)", "\tcmd", "\rcmd", "safe text"],
            "num": [1, 2, 3, 4, 5, 6, 7],
        }
    )
    safe = sanitize_for_csv_export(df)

    assert safe["note"].tolist() == [
        "'=1+1",
        "'+cmd",
        "'-2+3",
        "'@SUM(A1)",
        "'\tcmd",
        "'\rcmd",
        "safe text",
    ]
    assert safe["num"].tolist() == [1, 2, 3, 4, 5, 6, 7]


def test_cleaning_errors():
    df = pd.DataFrame({"a": [1, 2], "all_null": [None, None]})
    with pytest.raises(CleaningOperationError):
        apply_cleaning_step(df, "unknown_op")
    with pytest.raises(CleaningOperationError):
        apply_cleaning_step(df, "impute_missing", {"column": "missing_col"})
    with pytest.raises(CleaningOperationError):
        apply_cleaning_step(
            df, "impute_missing", {"column": "all_null", "strategy": "mode"}
        )
    with pytest.raises(CleaningOperationError):
        apply_cleaning_step(
            df, "impute_missing", {"column": "a", "strategy": "constant"}
        )
    with pytest.raises(CleaningOperationError):
        apply_cleaning_step(df, "drop_columns", {"columns": ["nonexistent"]})
