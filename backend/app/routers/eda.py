import json
import math
import asyncio
from concurrent.futures import ThreadPoolExecutor
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from threading import Event
from app.services import dataset_store, eda_engine, insights
from app.services.workspace_identity import authorize, workspace_identity
from loguru import logger

_eda_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="eda-worker")
_EDA_CACHE_VERSION = 2


def _sanitize(obj):
    """Recursively replace NaN/Inf floats and numpy scalars with JSON-safe values."""
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    elif isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [_sanitize(i) for i in obj]
    elif hasattr(obj, "item"):          # numpy scalar (int64, float64, …)
        return _sanitize(obj.item())
    elif hasattr(obj, "tolist"):        # numpy array
        return _sanitize(obj.tolist())
    return obj


router = APIRouter(prefix="/api/dataset", tags=["eda"])


def _sse(event: dict) -> str:
    return f"data: {json.dumps(_sanitize(event), ensure_ascii=False, separators=(',', ':'))}\n\n"


def _load_eda(dataset_id: str, ai_insights: bool):
    if ai_insights:
        try:
            cached = dataset_store.load_eda_cache(dataset_id)
            if cached and cached.get("coverage_version") == _EDA_CACHE_VERSION and dataset_store.dataset_exists(dataset_id):
                return _sse({"type": "complete", "data": cached}), None
        except Exception as error:
            logger.warning(f"Failed to read EDA cache: {error}")
    return None, dataset_store.load_dataframe(dataset_id)


def _chart_insights(data: dict) -> dict:
    return {
        **{
            key: [chart.get("ai_insight") for chart in data[key]]
            for key in ("numerical_columns", "categorical_columns", "custom_analyses")
        },
        "correlation_insight": data.get("correlation_insight"),
    }


@router.get("/{dataset_id}/eda")
async def get_eda(
    dataset_id: str,
    ai_insights: bool = Query(default=True),
    progressive: bool = Query(default=False),
    owner: str = Depends(workspace_identity),
):
    await run_in_threadpool(authorize, dataset_id, owner)
    try:
        cached, df = await run_in_threadpool(_load_eda, dataset_id, ai_insights)
    except dataset_store.DatasetNotFoundError:
        raise HTTPException(status_code=404, detail="Dataset not found")

    async def event_stream():
        if cached is not None:
            yield cached
            return

        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()
        stopped = Event()

        def publish(payload):
            if not stopped.is_set() and not loop.is_closed():
                loop.call_soon_threadsafe(queue.put_nowait, payload)

        def run_eda():
            sent_results = False
            try:
                for event in eda_engine.run_full_eda_generator(
                    df, generate_ai_insights=ai_insights, progressive=progressive,
                ):
                    if stopped.is_set():
                        return
                    if event["type"] == "results":
                        event["data"]["dataset_id"] = dataset_id
                        sent_results = True
                    if event["type"] == "complete":
                        data = _sanitize(event["data"])
                        data["dataset_id"] = dataset_id
                        data["coverage_version"] = _EDA_CACHE_VERSION
                        if sent_results:
                            publish(_sse({"type": "insights", "data": _chart_insights(data)}))
                        else:
                            publish(_sse({"type": "complete", "data": data}))
                        if ai_insights:
                            try:
                                dataset_store.save_eda_cache(dataset_id, data)
                            except Exception as error:
                                logger.warning(f"Failed to save EDA cache: {error}")
                    else:
                        publish(_sse(event))
            except Exception as error:
                logger.exception("EDA generation failed")
                publish(_sse({"type": "error", "error": str(error)}))
            finally:
                publish(None)

        worker = loop.run_in_executor(_eda_executor, run_eda)
        try:
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=300)
                except asyncio.TimeoutError:
                    logger.error("EDA stream timed out waiting for next event")
                    yield _sse({"type": "error", "error": "EDA generation timed out"})
                    return
                if payload is None:
                    return
                yield payload
        finally:
            stopped.set()
            worker.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/{dataset_id}/executive-summary")
def get_executive_summary(dataset_id: str, owner: str = Depends(workspace_identity)):
    authorize(dataset_id, owner)
    cached = dataset_store.load_summary_cache(dataset_id)
    if cached:
        return cached

    try:
        df = dataset_store.load_dataframe(dataset_id)
    except dataset_store.DatasetNotFoundError:
        raise HTTPException(status_code=404, detail="Dataset not found")

    from app.services import preprocessing

    summary = {
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "memory_mb": round(df.memory_usage(deep=True).sum() / (1024 * 1024), 3),
    }
    cleaning = preprocessing.analyze(df)
    try:
        text = insights.explain_dataset_overview(summary, cleaning.model_dump())
    except Exception as e:
        logger.error(f"Failed to generate executive summary: {e}")
        text = (
            "AI executive summary generation failed due to API connectivity issues. "
            "Please try again later."
        )

    result = {"executive_summary": text}
    try:
        dataset_store.save_summary_cache(dataset_id, result)
    except Exception as e:
        logger.error(f"Failed to save summary cache: {e}")

    return result
