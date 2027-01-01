from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from supabase import Client

from app.core.database import get_supabase_client
from app.core.security import CurrentUser, get_current_user
from app.schemas.analytics import (
    AnalysisRunRequest,
    AnalysisRunResponse,
    ChartCreate,
    ChartResponse,
)
from app.services import analytics as analytics_service
from app.services.storage import StorageError, get_storage_client

router = APIRouter(
    prefix="/api/v1/projects/{project_id}",
    tags=["analytics"],
)


@router.post(
    "/analysis-runs",
    status_code=status.HTTP_201_CREATED,
    response_model=AnalysisRunResponse,
)
def run_analysis_endpoint(
    project_id: UUID,
    payload: AnalysisRunRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Client = Depends(get_supabase_client),
    storage_client: Client = Depends(get_storage_client),
) -> dict:
    """Run an EDA, insight, or statistical analysis on a dataset version."""
    _ = current_user
    try:
        run = analytics_service.create_analysis_run(
            db=db,
            storage_client=storage_client,
            project_id=project_id,
            payload=payload,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project, dataset, or version not found",
        )
    return run


@router.get("/analysis-runs", response_model=list[AnalysisRunResponse])
def list_analysis_runs_endpoint(
    project_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: Client = Depends(get_supabase_client),
) -> list[dict]:
    """List analysis runs for an authorized project."""
    _ = current_user
    runs = analytics_service.list_analysis_runs(
        db, project_id, limit=limit, offset=offset
    )
    if runs is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    return runs


@router.post(
    "/charts",
    status_code=status.HTTP_201_CREATED,
    response_model=ChartResponse,
)
def save_chart_endpoint(
    project_id: UUID,
    payload: ChartCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: Client = Depends(get_supabase_client),
) -> dict:
    """Save a Plotly chart specification for an authorized project version."""
    _ = current_user
    chart = analytics_service.create_chart(db, project_id, payload)
    if chart is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project or dataset version not found",
        )
    return chart


@router.get("/charts", response_model=list[ChartResponse])
def list_charts_endpoint(
    project_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: Client = Depends(get_supabase_client),
) -> list[dict]:
    """List saved charts for an authorized project."""
    _ = current_user
    charts = analytics_service.list_charts(db, project_id, limit=limit, offset=offset)
    if charts is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    return charts


@router.delete("/charts/{chart_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chart_endpoint(
    project_id: UUID,
    chart_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Client = Depends(get_supabase_client),
) -> Response:
    """Delete a saved chart belonging to an authorized project."""
    _ = current_user
    if not analytics_service.delete_chart(db, project_id, chart_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chart not found",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
