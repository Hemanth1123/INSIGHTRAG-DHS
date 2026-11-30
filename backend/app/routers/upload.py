import hashlib
import json
import time
import uuid
from threading import Lock
from datetime import date
from typing import Literal

from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks, Depends, Query
from starlette.concurrency import run_in_threadpool
import pandas as pd

from app.config import settings
from app.services import ingestion, preprocessing, dataset_store, chat_service, vector_store
from app.services import workspace_store, conversation_store
from app.services.workspace_identity import authorize, workspace_identity
from app.models.schemas import UploadResponse, CleaningReport, DatasetStatusResponse, JoinRequest, ModelJoin, ModelRequest

router = APIRouter(prefix="/api/dataset", tags=["dataset"])
_upload_locks = [Lock() for _ in range(32)]


@router.post("/upload", response_model=UploadResponse)
async def upload_dataset(
    background_tasks: BackgroundTasks, file: UploadFile = File(...), for_modeling: bool = False,
    owner: str = Depends(workspace_identity),
):
    raw = await file.read()
    size_mb = len(raw) / (1024 * 1024)
    if size_mb > settings.max_upload_mb:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Max is {settings.max_upload_mb} MB.",
        )

    return await run_in_threadpool(_parse_upload, file, raw, for_modeling, owner, background_tasks)


def _parse_upload(file, raw, for_modeling, owner, background_tasks):
    filename = file.filename or "uploaded"
    fingerprint = workspace_store.digest(
        owner, filename.rsplit(".", 1)[-1].lower(), str(for_modeling),
        hashlib.sha256(raw).hexdigest(),
    )
    cache_key = "explorer:v1:upload:" + fingerprint
    with _upload_locks[int(fingerprint[:2], 16) % len(_upload_locks)]:
        cached = _cached_upload(cache_key, filename)
        if cached:
            return cached
        lock_key = cache_key + ":lock"
        version = uuid.uuid4().hex
        if settings.use_redis and not workspace_store.claim(lock_key, {"version": version}, 300):
            for _ in range(5):
                time.sleep(0.2)
                if cached := _cached_upload(cache_key, filename):
                    return cached
            raise HTTPException(409, "This table is already being uploaded. Retry when the first upload finishes.")
        try:
            if settings.use_redis and (cached := _cached_upload(cache_key, filename)):
                return cached
            df = ingestion.read_uploaded_file(file, raw)
            df.columns = df.columns.map(str)
            if not df.columns.is_unique:
                raise HTTPException(status_code=400, detail="Table column names must be unique.")
            if not for_modeling:
                df = preprocessing.apply_basic_cleaning(df)
            result = register_dataset(df, filename, owner, background_tasks, index=not for_modeling)
            workspace_store.put(cache_key, {"dataset_id": result.dataset_id}, settings.dataset_ttl_seconds if settings.use_redis else None)
            return result
        finally:
            if settings.use_redis:
                workspace_store.release(lock_key, version)


def _cached_upload(cache_key: str, filename: str) -> UploadResponse | None:
    cached = workspace_store.get(cache_key)
    if cached:
        metadata = workspace_store.dataset_metadata(cached["dataset_id"])
        if metadata and dataset_store.dataset_exists(cached["dataset_id"]):
            return UploadResponse(**{**metadata["upload"], "filename": filename})
    return None


def register_dataset(
    df: pd.DataFrame, filename: str, owner: str, background_tasks: BackgroundTasks,
    *, index: bool = True, related: list[str] | None = None, relationships: list[dict] | None = None,
) -> UploadResponse:
    df.index = pd.RangeIndex(len(df))
    preview = json.loads(df.head(10).to_json(orient="records", date_format="iso"))
    dataset_id = dataset_store.save_dataframe(df)
    result = UploadResponse(
        dataset_id=dataset_id,
        filename=filename,
        rows=df.shape[0],
        columns=df.shape[1],
        column_names=df.columns.tolist(),
        dtypes={c: str(t) for c, t in df.dtypes.items()},
        preview=preview,
    )
    workspace_store.put(workspace_store.metadata_key(dataset_id), {
        "dataset_id": dataset_id,
        "owner": owner,
        "upload": result.model_dump(mode="json"),
        "related": related or [],
        "relationships": relationships or [],
    }, max(settings.dataset_ttl_seconds - 1, 1) if settings.use_redis else None)
    if index:
        chat_service.set_dataset_status(dataset_id, "processing", "Dataset is ready for indexing.")
        background_tasks.add_task(chat_service.ensure_dataset_indexed, dataset_id, df)
    return result


@router.post("/join", response_model=UploadResponse)
def join_datasets(request: JoinRequest, background_tasks: BackgroundTasks, owner: str = Depends(workspace_identity)):
    model = ModelRequest(
        left_id=request.left_id,
        name=request.name,
        joins=[ModelJoin(**request.model_dump())],
    )
    return create_model(model, background_tasks, owner)


@router.post("/model", response_model=UploadResponse)
def create_model(request: ModelRequest, background_tasks: BackgroundTasks, owner: str = Depends(workspace_identity)):
    sources = list(dict.fromkeys([request.left_id, *(join.right_id for join in request.joins)]))
    metadata = [authorize(source, owner) for source in sources]
    related = list(dict.fromkeys(sources + [source for item in metadata for source in item["related"]]))
    settings_key = workspace_store.digest(owner, request.model_dump_json())
    cache_key = "explorer:v1:model:" + settings_key
    cached = workspace_store.get(cache_key)
    if cached and (saved := workspace_store.dataset_metadata(cached["dataset_id"])):
        if dataset_store.dataset_exists(saved["dataset_id"]):
            return UploadResponse(**saved["upload"])
    try:
        left = dataset_store.load_dataframe(request.left_id)
    except dataset_store.DatasetNotFoundError:
        raise HTTPException(status_code=404, detail="The base table is unavailable. Upload it again.")

    for position, join in enumerate(request.joins, start=2):
        try:
            right = dataset_store.load_dataframe(join.right_id)
        except dataset_store.DatasetNotFoundError:
            raise HTTPException(status_code=404, detail=f"Table {position} is unavailable. Upload it again.")
        try:
            left = merge_tables(left, right, join)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=f"Table {position}: {error}")
    result = register_dataset(
        left, request.name, owner, background_tasks, related=related,
        relationships=[{"base_id": request.left_id}, *(join.model_dump() for join in request.joins)],
    )
    workspace_store.put(cache_key, {"dataset_id": result.dataset_id}, settings.dataset_ttl_seconds if settings.use_redis else None)
    return result


def merge_tables(left: pd.DataFrame, right: pd.DataFrame, request: ModelJoin) -> pd.DataFrame:
    if request.left_key not in left or request.right_key not in right:
        raise ValueError("Choose an existing key from each table.")

    right = right.dropna(subset=[request.right_key])
    if not left[request.left_key].dropna().is_unique and not right[request.right_key].is_unique:
        raise ValueError("Join keys must be unique on at least one side.")

    # Preserve the left column names and create a distinct name for every right column.
    occupied = set(left.columns) | set(right.columns)
    renamed = {}
    for column in right.columns:
        if column not in left or column == request.left_key == request.right_key:
            continue
        candidate = f"{column}_right"
        while candidate in occupied:
            candidate += "_right"
        renamed[column] = candidate
        occupied.add(candidate)

    try:
        joined = left.merge(
            right.rename(columns=renamed),
            how=request.how,
            left_on=request.left_key,
            right_on=renamed.get(request.right_key, request.right_key),
        )
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("The selected keys could not be joined. Check their data types.") from error

    if joined.empty:
        raise ValueError("No matching rows. Check the selected keys or use a left join.")
    return joined


@router.get("/{dataset_id}/cleaning-report", response_model=CleaningReport)
def get_cleaning_report(dataset_id: str, owner: str = Depends(workspace_identity)):
    authorize(dataset_id, owner)
    try:
        df = dataset_store.load_dataframe(dataset_id)
    except dataset_store.DatasetNotFoundError:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return preprocessing.analyze(df)


@router.get("/{dataset_id}/status", response_model=DatasetStatusResponse)
def get_dataset_status(dataset_id: str, owner: str = Depends(workspace_identity)):
    metadata = authorize(dataset_id, owner)
    return DatasetStatusResponse(**chat_service.get_dataset_status(dataset_id, metadata=metadata))


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: str, owner: str = Depends(workspace_identity)):
    authorize(dataset_id, owner)
    dataset_store.delete_dataframe(dataset_id)
    workspace_store.delete(
        workspace_store.metadata_key(dataset_id), f"explorer:v1:indexed:{dataset_id}", f"explorer:v1:suggestions:{dataset_id}"
    )
    workspace_store.delete_prefix("explorer:v1:result:" + workspace_store.digest(owner, dataset_id) + ":")
    conversation_store.purge_dataset(owner, dataset_id)
    vector_store.delete_dataset_vectors(dataset_id)
    return {"status": "ok", "deleted": dataset_id}

@router.get("/{dataset_id}/metadata")
def get_dataset_metadata(dataset_id: str, owner: str = Depends(workspace_identity)):
    metadata = authorize(dataset_id, owner)
    related = []
    for source_id in metadata.get("related", [])[:60]:
        source = workspace_store.dataset_metadata(source_id)
        if source and source["owner"] == owner:
            related.append({"dataset_id": source_id, "filename": source["upload"]["filename"]})
    return {"relationships": metadata.get("relationships", []), "related": related}


@router.get("/{dataset_id}/preview")
def preview_dataset(
    dataset_id: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
    search: str = Query("", max_length=150), sort: str = Query("", max_length=200),
    descending: bool = False, owner: str = Depends(workspace_identity),
):
    authorize(dataset_id, owner)
    df = _workspace_frame(dataset_id)
    if search.strip():
        matches = pd.Series(False, index=df.index)
        for column in df:
            matches |= df[column].astype("string").str.contains(search.strip(), case=False, regex=False, na=False)
            if matches.all():
                break
        df = df.loc[matches]
    if sort:
        if sort not in df:
            raise HTTPException(400, "Choose an existing sort column.")
        try:
            df = df.sort_values(sort, ascending=not descending, kind="stable")
        except (ValueError, TypeError):
            raise HTTPException(400, "This column contains values that cannot be sorted together.")
    window = df.iloc[offset:offset + limit]
    return {"columns": list(df.columns), "rows": json.loads(window.to_json(orient="records", date_format="iso")), "total": len(df)}


def _workspace_frame(dataset_id: str) -> pd.DataFrame:
    try:
        return dataset_store.load_dataframe(dataset_id)
    except dataset_store.DatasetNotFoundError:
        raise HTTPException(404, "Dataset not found.")


@router.get("/{dataset_id}/chart")
def build_workspace_chart(
    dataset_id: str, kind: Literal["line", "area", "bar", "scatter", "donut"],
    dimension: str, measure: str, aggregate: Literal["sum", "mean", "count"] = "sum",
    filter_column: str = "", filter_value: str = "",
    date_column: str = "", start: date | None = None, end: date | None = None,
    owner: str = Depends(workspace_identity),
):
    from app.services import dynamic_chart_engine

    authorize(dataset_id, owner)
    df = _workspace_frame(dataset_id)
    if dimension not in df or (aggregate != "count" or kind == "scatter") and measure not in df:
        raise HTTPException(400, "Choose existing columns for the chart.")
    if filter_column:
        if filter_column not in df:
            raise HTTPException(400, "Choose an existing filter column.")
        df = df.loc[df[filter_column].astype("string").str.casefold().eq(filter_value.strip().casefold()).fillna(False)]
    if start or end:
        if date_column not in df:
            raise HTTPException(400, "Choose a date column.")
        dates = pd.to_datetime(df[date_column], errors="coerce", utc=True).dt.date
        if start and end and start > end:
            raise HTTPException(400, "The start date must precede the end date.")
        matching = dates.notna()
        if start:
            matching &= dates.ge(start)
        if end:
            matching &= dates.le(end)
        df = df.loc[matching]

    selected = len(df)
    if not selected:
        return {"chart": None, "rows": 0, "note": "No rows match the current filters."}
    if kind == "scatter":
        if dimension == measure or not all(pd.api.types.is_numeric_dtype(df[column]) for column in (dimension, measure)):
            raise HTTPException(400, "Scatter plots require two distinct numeric columns.")
        chart = dynamic_chart_engine.build_scatter(df, dimension, measure)
        displayed = len(chart["data"][0]["x"])
        available = chart["available_points"]
        note = f"Showing {displayed:,} of {available:,} finite pairs."
    else:
        groups = df.groupby(dimension, observed=True, sort=False)
        if aggregate == "count":
            values = groups.size()
            label = "Row count"
        else:
            if not pd.api.types.is_numeric_dtype(df[measure]):
                raise HTTPException(400, "Choose a numeric measure.")
            values = groups[measure].sum(min_count=1) if aggregate == "sum" else groups[measure].mean()
            label = f"{aggregate.title()} of {measure}"
        values = values.replace([float("inf"), -float("inf")], None).dropna()
        if not len(values):
            return {"chart": None, "rows": selected, "note": "No values remain for the selected measure."}
        total = len(values)
        if kind in ("line", "area"):
            values = values.sort_index().iloc[:250]
        else:
            values = values.sort_values(ascending=False, kind="stable").iloc[:20]
        categories = [str(value) for value in values.index]
        y = values.tolist()
        if kind == "donut":
            if (values < 0).any() or not values.sum():
                raise HTTPException(400, "Donut charts require nonnegative groups with a positive total.")
            trace = {"type": "pie", "labels": categories, "values": y, "hole": 0.58}
        elif kind == "bar":
            trace = {"type": "bar", "x": categories, "y": y, "hovertemplate": "%{x}<br>%{y}<extra></extra>"}
        else:
            trace = {"type": "scatter", "mode": "lines+markers", "x": categories, "y": y,
                     "fill": "tozeroy" if kind == "area" else "none"}
        chart = {"type": "plotly", "data": [trace], "layout": {"xaxis": {"title": dimension}, "yaxis": {"title": label}}}
        note = f"Showing {len(values):,} of {total:,} groups from {selected:,} matching rows."
    return {"chart": chart, "rows": selected, "note": note}


@router.get("/{dataset_id}/column-profile")
def get_column_profile(dataset_id: str, column: str, owner: str = Depends(workspace_identity)):
    authorize(dataset_id, owner)
    df = _workspace_frame(dataset_id)
    if column not in df:
        raise HTTPException(400, "Choose an existing column.")
    series = df[column]
    values = series.dropna()
    profile = {"Nonblank": len(values), "Missing": len(series) - len(values), "Distinct": int(values.nunique())}
    if pd.api.types.is_numeric_dtype(values) and not pd.api.types.is_bool_dtype(values):
        values = values.replace([float("inf"), -float("inf")], None).dropna()
        if len(values):
            profile.update({"Minimum": float(values.min()), "Maximum": float(values.max()), "Mean": float(values.mean())})
    return json.loads(pd.Series(profile).to_json())
