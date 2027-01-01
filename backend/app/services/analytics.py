from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import UUID

import pandas as pd
from supabase import Client

from app.analytics import eda, insights, stats_tests
from app.schemas.analytics import AnalysisRunRequest, ChartCreate
from app.services import projects as project_service
from app.services import storage as storage_service


def _run_insights(df: pd.DataFrame) -> dict[str, Any]:
    cards = insights.generate_insight_cards(df)
    return {"cards": cards, "count": len(cards)}


def _run_bootstrap(df: pd.DataFrame, column: str, **kwargs: Any) -> dict[str, Any]:
    if column not in df.columns:
        raise ValueError(f"Column '{column}' not found in dataset.")
    if pd.api.types.is_bool_dtype(df[column]) or not pd.api.types.is_numeric_dtype(
        df[column]
    ):
        raise ValueError(f"Column '{column}' must be numeric.")
    result = stats_tests.bootstrap_ci(df[column], **kwargs)
    result["column"] = column
    return result


_ANALYSIS_RUNNERS: dict[str, Callable[..., dict[str, Any]]] = {
    "univariate_numeric": eda.univariate_numeric,
    "univariate_categorical": eda.univariate_categorical,
    "bivariate_scatter": eda.bivariate_scatter,
    "bivariate_grouped_box": eda.bivariate_grouped_box,
    "bivariate_crosstab": eda.bivariate_crosstab,
    "correlation_matrix": eda.correlation_matrix,
    "time_series_trend": eda.time_series_trend,
    "insights": _run_insights,
    "two_group_test": stats_tests.run_two_group_test,
    "anova_test": stats_tests.run_anova_test,
    "chi_square_test": stats_tests.run_chi_square_test,
    "bootstrap_ci": _run_bootstrap,
}


def _resolve_project_version(
    db: Client,
    project_id: UUID,
    dataset_id: UUID,
    version_id: UUID | None = None,
) -> dict[str, Any] | None:
    """Verify project, dataset, and version ownership and return the version row."""
    if project_service.get_project_by_id(db, project_id) is None:
        return None

    ds_res = (
        db.table("datasets")
        .select("id")
        .eq("id", str(dataset_id))
        .eq("project_id", str(project_id))
        .limit(1)
        .execute()
    )
    if not ds_res.data:
        return None

    query = db.table("dataset_versions").select("*").eq("dataset_id", str(dataset_id))
    if version_id is not None:
        query = query.eq("id", str(version_id))
    else:
        query = query.order("version_no", desc=True)
    ver_res = query.limit(1).execute()
    return ver_res.data[0] if ver_res.data else None


def _version_belongs_to_project(
    db: Client, project_id: UUID, version_id: UUID
) -> bool:
    """Check whether version_id exists inside an accessible dataset of project_id."""
    if project_service.get_project_by_id(db, project_id) is None:
        return False
    ver_res = (
        db.table("dataset_versions")
        .select("id, dataset_id")
        .eq("id", str(version_id))
        .limit(1)
        .execute()
    )
    if not ver_res.data:
        return False
    dataset_id = ver_res.data[0]["dataset_id"]
    ds_res = (
        db.table("datasets")
        .select("id")
        .eq("id", str(dataset_id))
        .eq("project_id", str(project_id))
        .limit(1)
        .execute()
    )
    return bool(ds_res.data)


def _load_version_dataframe(
    storage_client: Client, storage_key: str
) -> pd.DataFrame:
    """Download stored dataset version bytes and parse into a Pandas DataFrame."""
    raw_bytes = storage_service.download_bytes(storage_client, storage_key)
    if storage_key.lower().endswith(".xlsx"):
        return pd.read_excel(io.BytesIO(raw_bytes), engine="openpyxl")
    if storage_key.lower().endswith(".tsv"):
        return pd.read_csv(io.BytesIO(raw_bytes), sep="\t")
    return pd.read_csv(io.BytesIO(raw_bytes))


def create_analysis_run(
    db: Client,
    storage_client: Client,
    project_id: UUID,
    payload: AnalysisRunRequest,
) -> dict[str, Any] | None:
    """Execute an EDA, insight, or statistical test run and persist its result."""
    version = _resolve_project_version(
        db, project_id, payload.dataset_id, payload.version_id
    )
    if version is None:
        return None

    runner = _ANALYSIS_RUNNERS[payload.kind]
    df = _load_version_dataframe(storage_client, version["storage_key"])
    started_at = datetime.now(timezone.utc).isoformat()
    try:
        result_json = runner(df, **payload.params)
    except TypeError as exc:
        raise ValueError(f"Invalid parameters for '{payload.kind}': {exc}") from exc
    finished_at = datetime.now(timezone.utc).isoformat()

    res = (
        db.table("analysis_runs")
        .insert(
            {
                "project_id": str(project_id),
                "version_id": version["id"],
                "kind": payload.kind,
                "config_json": {
                    "dataset_id": str(payload.dataset_id),
                    "params": payload.params,
                },
                "result_json": result_json,
                "status": "completed",
                "started_at": started_at,
                "finished_at": finished_at,
            }
        )
        .execute()
    )
    return res.data[0]


def list_analysis_runs(
    db: Client, project_id: UUID, limit: int = 20, offset: int = 0
) -> list[dict[str, Any]] | None:
    """List persisted analysis runs for an authorized project."""
    if project_service.get_project_by_id(db, project_id) is None:
        return None
    res = (
        db.table("analysis_runs")
        .select("*")
        .eq("project_id", str(project_id))
        .order("started_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
    )
    return res.data


def create_chart(
    db: Client, project_id: UUID, payload: ChartCreate
) -> dict[str, Any] | None:
    """Save a Plotly chart specification linked to an authorized project version."""
    if not _version_belongs_to_project(db, project_id, payload.version_id):
        return None
    res = (
        db.table("charts")
        .insert(
            {
                "project_id": str(project_id),
                "version_id": str(payload.version_id),
                "title": payload.title,
                "chart_spec_json": payload.chart_spec_json,
            }
        )
        .execute()
    )
    return res.data[0]


def list_charts(
    db: Client, project_id: UUID, limit: int = 20, offset: int = 0
) -> list[dict[str, Any]] | None:
    """List saved charts belonging to an authorized project."""
    if project_service.get_project_by_id(db, project_id) is None:
        return None
    res = (
        db.table("charts")
        .select("*")
        .eq("project_id", str(project_id))
        .order("created_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
    )
    return res.data


def delete_chart(db: Client, project_id: UUID, chart_id: UUID) -> bool:
    """Delete a saved chart belonging to an authorized project."""
    if project_service.get_project_by_id(db, project_id) is None:
        return False
    res = (
        db.table("charts")
        .delete()
        .eq("id", str(chart_id))
        .eq("project_id", str(project_id))
        .execute()
    )
    return bool(res.data)
