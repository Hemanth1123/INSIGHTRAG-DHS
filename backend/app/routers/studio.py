"""Authenticated manual visualization, export, and dashboard endpoints."""
import csv
import io
import json
import tempfile
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.models.studio import StudioChartQuery, StudioDashboard, StudioQuery, StudioSource
from app.services import dataset_store, studio_charts, studio_data, workspace_store
from app.services.workspace_identity import authorize, workspace_identity

router = APIRouter(prefix="/api/studio", tags=["visual studio"])
_CACHE_TTL = 300
_DASHBOARD_TTL = 365 * 24 * 3600


def _fail(error):
    if isinstance(error, dataset_store.DatasetNotFoundError):
        raise HTTPException(404, "A selected dataset no longer exists.") from error
    raise HTTPException(400, str(error)) from error


def _source(spec, owner, metadata=None):
    try:
        return studio_data.source_frame(spec, owner, metadata)
    except (dataset_store.DatasetNotFoundError, ValueError, TypeError, OverflowError) as error:
        _fail(error)


def _selection(frame, spec):
    try:
        return studio_data.selection_frames(frame, spec)
    except (ValueError, TypeError, OverflowError) as error:
        _fail(error)


@router.get("/catalog")
def catalog():
    return list(studio_charts.CATALOG.values())


@router.post("/source")
def source(spec: StudioSource, owner: str = Depends(workspace_identity)):
    frame, metadata = _source(spec, owner)
    profiles, relationships = studio_data.profiles_for(frame)
    return {"rows": len(frame), "column_count": len(frame.columns), "columns": profiles, "relationships": relationships,
            "sources": [{"id": key, "name": value.get("upload", {}).get("filename", key)}
                        for key, value in metadata.items()], "joins": spec.model_dump()["joins"]}


@router.post("/rows")
def rows(spec: StudioQuery, offset: int = Query(default=0, ge=0),
         limit: int = Query(default=100, ge=1, le=100), owner: str = Depends(workspace_identity)):
    frame, _ = _source(spec.source, owner)
    filtered, selected = _selection(frame, spec)
    window = filtered.iloc[offset:offset+limit]
    status = window.index.isin(selected.index)
    records = studio_data.as_records(window)
    return {"total": len(frame), "eligible": len(filtered), "selected": len(selected),
            "columns": list(frame.columns), "offset": offset,
            "rows": [{"id": int(row_id), "selected": bool(checked), "values": values}
                     for row_id, checked, values in zip(window.index, status, records)]}


def _chart(frame, spec):
    _, selected = _selection(frame, spec)
    try:
        return studio_charts.studio_result(selected, spec, studio_data.profiles_for(frame)[0])
    except (ValueError, TypeError, OverflowError, ZeroDivisionError, KeyError) as error:
        _fail(error)


@router.post("/render")
def render(spec: StudioChartQuery, owner: str = Depends(workspace_identity)):
    # Authorize all sources before consulting the owner-scoped result cache.
    metadata = studio_data.authorize_sources(spec.source, owner)
    key = "explorer:studio:chart:v2:" + workspace_store.digest(owner, spec.model_dump_json())
    cached = workspace_store.get(key)
    if cached is not None:
        return {**cached, "cached": True}
    frame, _ = _source(spec.source, owner, metadata)
    result, _ = _chart(frame, spec)
    result["evidence"]["source_rows"] = len(frame)
    if len(workspace_store.encode(result)) <= 1_200_000:
        workspace_store.put(key, result, _CACHE_TTL)
    return {**result, "cached": False}


def _safe_cell(value):
    value = studio_data.clean(value)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value


def _csv_rows(frame):
    yield "\ufeff"
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([_safe_cell(column) for column in frame.columns])
    for index, row in enumerate(frame.itertuples(index=False, name=None), start=1):
        writer.writerow([_safe_cell(value) for value in row])
        if index % 1000 == 0:
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
    if buffer.tell():
        yield buffer.getvalue()


def _stream_file(file):
    try:
        while chunk := file.read(65536):
            yield chunk
    finally:
        file.close()


@router.post("/export/{format}")
def export(format: Literal["csv", "xlsx"], spec: StudioChartQuery, owner: str = Depends(workspace_identity)):
    frame, _ = _source(spec.source, owner)
    _, data = _chart(frame, spec)
    headers = {"Content-Disposition": f'attachment; filename="visual-studio.{format}"'}
    if format == "csv":
        return StreamingResponse(_csv_rows(data), media_type="text/csv; charset=utf-8", headers=headers)

    from openpyxl import Workbook

    if len(data) + 1 > 1_048_576 or len(data.columns) > 16_384:
        raise HTTPException(400, "This result exceeds Excel worksheet limits. Export as CSV.")
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Chart data")
    sheet.append([_safe_cell(column) for column in data.columns])
    for row in data.itertuples(index=False, name=None):
        sheet.append([_safe_cell(value) for value in row])
    buffer = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    try:
        workbook.save(buffer)
        buffer.seek(0)
    except Exception:
        buffer.close()
        raise
    return StreamingResponse(_stream_file(buffer), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)


def _dash_key(owner):
    return "explorer:studio:dashboards:" + workspace_store.digest(owner)


@router.get("/dashboards")
def dashboards(owner: str = Depends(workspace_identity)):
    return (workspace_store.get(_dash_key(owner)) or {}).get("items", [])


def _update_dashboards(owner, change):
    key = _dash_key(owner)
    for _ in range(8):
        current = workspace_store.get(key) or {"version": "", "items": []}
        items = change(current["items"])
        updated = {"version": uuid.uuid4().hex, "items": items}
        if len(workspace_store.encode(updated)) > 1_200_000:
            raise HTTPException(413, "These dashboards contain too many explicit row selections. Use filters or ranges.")
        if workspace_store.compare_and_set(key, current["version"], updated, _DASHBOARD_TTL):
            return items
    raise HTTPException(409, "The dashboards changed in another tab. Try saving again.")


@router.put("/dashboards/{dashboard_id}")
def save_dashboard(dashboard_id: str, dashboard: StudioDashboard, owner: str = Depends(workspace_identity)):
    if dashboard_id != dashboard.id:
        raise HTTPException(400, "Dashboard IDs must match.")
    dataset_ids = set()
    for tile in dashboard.charts:
        dataset_ids.add(tile.query.source.dataset_id)
        dataset_ids.update(join.right_id for join in tile.query.source.joins)
    for dataset_id in dataset_ids:
        authorize(dataset_id, owner)
    payload = dashboard.model_dump(mode="json")
    def upsert(items):
        others = [item for item in items if item["id"] != dashboard_id]
        if len(others) >= 20:
            raise HTTPException(400, "Delete a saved dashboard before adding another. This workspace supports 20.")
        return [payload, *others]

    return _update_dashboards(owner, upsert)


@router.delete("/dashboards/{dashboard_id}")
def delete_dashboard(dashboard_id: str, owner: str = Depends(workspace_identity)):
    return _update_dashboards(owner, lambda items: [item for item in items if item["id"] != dashboard_id])
