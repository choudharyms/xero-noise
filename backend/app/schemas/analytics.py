from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AnalysisKind = Literal[
    "univariate_numeric",
    "univariate_categorical",
    "bivariate_scatter",
    "bivariate_grouped_box",
    "bivariate_crosstab",
    "correlation_matrix",
    "time_series_trend",
    "insights",
    "two_group_test",
    "anova_test",
    "chi_square_test",
    "bootstrap_ci",
]


class AnalysisRunRequest(BaseModel):
    """Payload to execute an EDA, insight, or statistical test run."""

    dataset_id: UUID
    version_id: UUID | None = None
    kind: AnalysisKind
    params: dict[str, Any] = Field(default_factory=dict)


class AnalysisRunResponse(BaseModel):
    """Persisted analysis run metadata and deterministic output."""

    id: UUID
    project_id: UUID
    version_id: UUID
    kind: str
    config_json: dict[str, Any]
    result_json: dict[str, Any] | None = None
    status: str
    started_at: datetime
    finished_at: datetime | None = None


class ChartCreate(BaseModel):
    """Payload to save a Plotly chart specification for a dataset version."""

    model_config = ConfigDict(str_strip_whitespace=True)

    version_id: UUID
    title: str = Field(..., min_length=1, max_length=200)
    chart_spec_json: dict[str, Any]


class ChartResponse(BaseModel):
    """Saved chart definition linked to a project and dataset version."""

    id: UUID
    project_id: UUID
    version_id: UUID
    title: str
    chart_spec_json: dict[str, Any]
    created_at: datetime
