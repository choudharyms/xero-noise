from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_supabase_client
from app.core.security import CurrentUser, get_current_user
from app.main import app
from app.services.storage import get_storage_client


@dataclass
class FakeResponse:
    data: list[dict]


class FakeBucket:
    def __init__(self, blobs: dict[str, bytes]):
        self._blobs = blobs

    def download(self, path: str) -> bytes:
        return self._blobs[path]


class FakeStorage:
    def __init__(self, blobs: dict[str, bytes]):
        self._blobs = blobs

    def from_(self, _bucket: str) -> FakeBucket:
        return FakeBucket(self._blobs)


class FakeTableQuery:
    """In-memory query builder simulating tables and chained RLS."""

    def __init__(self, store: dict[str, list[dict]], table: str, user_id: UUID):
        self._store = store
        self._table = table
        self._user_id = str(user_id)
        self._op = "select"
        self._payload: dict | None = None
        self._filters: list[tuple[str, str]] = []
        self._order_col: str | None = None
        self._order_desc = False
        self._range: tuple[int, int] | None = None
        self._limit: int | None = None

    def select(self, *_args):
        self._op = "select"
        return self

    def insert(self, payload: dict):
        self._op = "insert"
        self._payload = payload
        return self

    def delete(self):
        self._op = "delete"
        return self

    def eq(self, column: str, value: str):
        self._filters.append((column, str(value)))
        return self

    def order(self, column: str, desc: bool = False):
        self._order_col = column
        self._order_desc = desc
        return self

    def range(self, start: int, end: int):
        self._range = (start, end)
        return self

    def limit(self, count: int):
        self._limit = count
        return self

    def _owned_workspace_ids(self) -> set[str]:
        return {
            w["id"]
            for w in self._store["workspaces"]
            if w["owner_user_id"] == self._user_id
        }

    def _owned_project_ids(self) -> set[str]:
        ws_ids = self._owned_workspace_ids()
        return {
            p["id"] for p in self._store["projects"] if p["workspace_id"] in ws_ids
        }

    def _owned_dataset_ids(self) -> set[str]:
        pids = self._owned_project_ids()
        return {d["id"] for d in self._store["datasets"] if d["project_id"] in pids}

    def _is_visible(self, row: dict) -> bool:
        if self._table == "workspaces":
            return row["owner_user_id"] == self._user_id
        if self._table == "projects":
            return row["workspace_id"] in self._owned_workspace_ids()
        if self._table == "datasets":
            return row["project_id"] in self._owned_project_ids()
        if self._table == "dataset_versions":
            return row["dataset_id"] in self._owned_dataset_ids()
        if self._table in {"analysis_runs", "charts"}:
            return row["project_id"] in self._owned_project_ids()
        return False

    def execute(self) -> FakeResponse:
        now = datetime.now(timezone.utc).isoformat()
        rows = self._store[self._table]
        if self._op == "insert":
            assert self._payload is not None
            new_row = {"id": str(uuid4()), "created_at": now, **self._payload}
            if self._table == "projects":
                new_row["updated_at"] = now
            rows.append(new_row)
            return FakeResponse(data=[dict(new_row)])

        matched = [
            r
            for r in rows
            if self._is_visible(r)
            and all(str(r.get(c)) == v for c, v in self._filters)
        ]

        if self._op == "delete":
            deleted = [dict(r) for r in matched]
            matched_ids = {r["id"] for r in matched}
            self._store[self._table] = [r for r in rows if r["id"] not in matched_ids]
            return FakeResponse(data=deleted)

        if self._order_col:
            matched.sort(key=lambda r: r[self._order_col], reverse=self._order_desc)
        if self._range is not None:
            start, end = self._range
            matched = matched[start : end + 1]
        if self._limit is not None:
            matched = matched[: self._limit]
        return FakeResponse(data=[dict(r) for r in matched])


class FakeSupabaseClient:
    def __init__(self, store: dict[str, list[dict]], user_id: UUID, blobs: dict[str, bytes]):
        self._store = store
        self._user_id = user_id
        self.storage = FakeStorage(blobs)

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self._store, name, self._user_id)


@pytest.fixture()
def analytics_env():
    owner = CurrentUser(id=uuid4(), email="owner@example.com")
    active_user = {"user": owner}
    ws_id = str(uuid4())
    proj_id = str(uuid4())
    ds_id = str(uuid4())
    ver_id = str(uuid4())
    storage_key = f"projects/{proj_id}/datasets/{ds_id}/v1/data.csv"

    csv_data = (
        b"tenure,charges,plan,churn\n"
        b"1,20.0,Basic,Yes\n"
        b"2,25.0,Basic,Yes\n"
        b"3,30.0,Basic,Yes\n"
        b"4,32.0,Basic,Yes\n"
        b"5,35.0,Basic,Yes\n"
        b"10,80.0,Pro,No\n"
        b"12,90.0,Pro,No\n"
        b"14,100.0,Pro,No\n"
        b"16,110.0,Pro,No\n"
        b"18,120.0,Pro,No\n"
    )
    blobs: dict[str, bytes] = {storage_key: csv_data}
    store: dict[str, list[dict]] = {
        "workspaces": [{"id": ws_id, "owner_user_id": str(owner.id), "name": "Personal"}],
        "projects": [
            {
                "id": proj_id,
                "workspace_id": ws_id,
                "name": "Churn",
                "description": None,
                "created_at": "2026-01-01T00:00:00+00:00",
                "updated_at": "2026-01-01T00:00:00+00:00",
            }
        ],
        "datasets": [
            {
                "id": ds_id,
                "project_id": proj_id,
                "name": "churn.csv",
                "storage_key": storage_key,
                "file_type": "csv",
                "size_bytes": len(csv_data),
                "status": "profiled",
            }
        ],
        "dataset_versions": [
            {
                "id": ver_id,
                "dataset_id": ds_id,
                "version_no": 1,
                "parent_version_id": None,
                "storage_key": storage_key,
                "schema_json": {},
            }
        ],
        "analysis_runs": [],
        "charts": [],
    }

    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_supabase_client] = (
        lambda: FakeSupabaseClient(store, active_user["user"].id, blobs)
    )
    app.dependency_overrides[get_storage_client] = (
        lambda: FakeSupabaseClient(store, active_user["user"].id, blobs)
    )
    try:
        yield TestClient(app), active_user, proj_id, ds_id, ver_id
    finally:
        app.dependency_overrides.clear()


def test_analytics_requires_auth():
    client = TestClient(app)
    pid = uuid4()
    assert client.get(f"/api/v1/projects/{pid}/analysis-runs").status_code == 401
    assert client.get(f"/api/v1/projects/{pid}/charts").status_code == 401


def test_run_eda_insights_and_stats_persists_results(analytics_env):
    client, _active, proj_id, ds_id, ver_id = analytics_env

    # 1. EDA univariate numeric
    eda_res = client.post(
        f"/api/v1/projects/{proj_id}/analysis-runs",
        json={
            "dataset_id": ds_id,
            "kind": "univariate_numeric",
            "params": {"column": "charges"},
        },
    )
    assert eda_res.status_code == 201
    eda_body = eda_res.json()
    assert eda_body["version_id"] == ver_id
    assert eda_body["result_json"]["summary"]["count"] == 10
    assert "data" in eda_body["result_json"]["plotly_spec"]

    # 2. Insights
    ins_res = client.post(
        f"/api/v1/projects/{proj_id}/analysis-runs",
        json={"dataset_id": ds_id, "kind": "insights"},
    )
    assert ins_res.status_code == 201
    assert ins_res.json()["result_json"]["count"] >= 1

    # 3. Statistical test (two-group)
    stat_res = client.post(
        f"/api/v1/projects/{proj_id}/analysis-runs",
        json={
            "dataset_id": ds_id,
            "version_id": ver_id,
            "kind": "two_group_test",
            "params": {"numeric_col": "charges", "group_col": "churn"},
        },
    )
    assert stat_res.status_code == 201
    assert stat_res.json()["result_json"]["significant_at_0_05"] is True

    # 4. List runs
    list_res = client.get(f"/api/v1/projects/{proj_id}/analysis-runs")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 3


def test_save_list_and_delete_charts(analytics_env):
    client, _active, proj_id, _ds_id, ver_id = analytics_env

    save_res = client.post(
        f"/api/v1/projects/{proj_id}/charts",
        json={
            "version_id": ver_id,
            "title": "Charges Histogram",
            "chart_spec_json": {"data": [{"type": "histogram"}], "layout": {}},
        },
    )
    assert save_res.status_code == 201
    chart_id = save_res.json()["id"]

    list_res = client.get(f"/api/v1/projects/{proj_id}/charts")
    assert list_res.status_code == 200
    assert [c["id"] for c in list_res.json()] == [chart_id]

    del_res = client.delete(f"/api/v1/projects/{proj_id}/charts/{chart_id}")
    assert del_res.status_code == 204
    assert client.get(f"/api/v1/projects/{proj_id}/charts").json() == []


def test_invalid_analysis_params_and_cross_user_isolation(analytics_env):
    client, active_user, proj_id, ds_id, ver_id = analytics_env

    bad_col = client.post(
        f"/api/v1/projects/{proj_id}/analysis-runs",
        json={
            "dataset_id": ds_id,
            "kind": "univariate_numeric",
            "params": {"column": "plan"},
        },
    )
    assert bad_col.status_code == 422

    bad_args = client.post(
        f"/api/v1/projects/{proj_id}/analysis-runs",
        json={"dataset_id": ds_id, "kind": "bivariate_scatter", "params": {}},
    )
    assert bad_args.status_code == 422

    # Switch to User B: every endpoint must return 404
    active_user["user"] = CurrentUser(id=uuid4(), email="other@example.com")
    assert client.get(f"/api/v1/projects/{proj_id}/analysis-runs").status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/analysis-runs",
            json={"dataset_id": ds_id, "kind": "insights"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/charts",
            json={
                "version_id": ver_id,
                "title": "Hijacked",
                "chart_spec_json": {"data": []},
            },
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/projects/{proj_id}/charts").status_code == 404
