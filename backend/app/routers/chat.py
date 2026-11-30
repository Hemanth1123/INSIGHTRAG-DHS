"""Chat API with compatible JSON responses and opt-in SSE token streaming."""

import asyncio
import json
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from loguru import logger
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.models.schemas import ChatMessage, ChatRequest, ChatResponse, ChatSuggestionsResponse, DatasetStatusResponse
from app.services import chat_service, conversation_store, dataset_store, vector_store, workspace_store
from app.services.workspace_identity import authorize, workspace_identity

router = APIRouter(prefix="/api/chat", tags=["chat"])


async def _arguments(request: ChatRequest, owner: str):
    dataset_id = request.dataset_id.strip()
    message = request.message.strip()
    if not dataset_id or not message:
        raise HTTPException(400, "Dataset and message are required.")
    if len(message) > 4000:
        raise HTTPException(400, "Questions must be at most 4,000 characters.")
    metadata = await run_in_threadpool(authorize, dataset_id, owner)
    return {
        "dataset_id": dataset_id, "user_query": message,
        "session_id": request.session_id or "default", "top_k": request.top_k,
        "owner": owner, "metadata": metadata,
    }


@router.post("/query", response_model=ChatResponse)
async def query_chat(
    request: ChatRequest, background_tasks: BackgroundTasks, owner: str = Depends(workspace_identity)
):
    arguments = await _arguments(request, owner)
    try:
        return await chat_service.process_chat_query(**arguments, background=background_tasks)
    except dataset_store.DatasetNotFoundError:
        raise HTTPException(404, "Dataset not found.")
    except Exception as error:
        logger.bind(dataset_id=arguments["dataset_id"], error_type=type(error).__name__).error("Chat failed")
        raise HTTPException(500, "Chat could not complete. Try again.")


@router.post("/stream")
async def stream_chat(
    request: ChatRequest, background_tasks: BackgroundTasks, owner: str = Depends(workspace_identity)
):
    arguments = await _arguments(request, owner)

    async def events():
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()
        active = True

        def delta(text):
            if active and not loop.is_closed():
                loop.call_soon_threadsafe(queue.put_nowait, {"type": "delta", "text": text})

        async def run():
            try:
                result = await chat_service.process_chat_query(**arguments, background=background_tasks, on_delta=delta)
                await queue.put({"type": "complete", "data": result.model_dump(mode="json")})
            except dataset_store.DatasetNotFoundError:
                await queue.put({"type": "error", "error": "Dataset not found."})
            except Exception as error:
                logger.bind(dataset_id=arguments["dataset_id"], error_type=type(error).__name__).error("Chat stream failed")
                await queue.put({"type": "error", "error": "Chat could not complete. Try again."})

        task = asyncio.create_task(run())
        try:
            while True:
                event = await queue.get()
                yield "data: " + json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n\n"
                if event["type"] in {"complete", "error"}:
                    return
        finally:
            active = False
            task.cancel()

    return StreamingResponse(
        events(), media_type="text/event-stream", background=background_tasks,
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/history/{dataset_id}", response_model=list[ChatMessage])
def get_chat_history(dataset_id: str, session_id: str = Query(default="default", max_length=128),
                     limit: int = Query(default=30, ge=2, le=200),
                     owner: str = Depends(workspace_identity)):
    authorize(dataset_id, owner)
    return conversation_store.history(conversation_store.scope(owner, dataset_id, session_id))[-limit:]


@router.delete("/history/{dataset_id}")
def clear_chat_history(dataset_id: str, background_tasks: BackgroundTasks,
                       session_id: str = Query(default="default", max_length=128),
                       owner: str = Depends(workspace_identity)):
    authorize(dataset_id, owner)
    scope = conversation_store.scope(owner, dataset_id, session_id)
    cleared = conversation_store.clear(scope)
    if cleared:
        background_tasks.add_task(vector_store.delete_episode_scope, dataset_id, scope, cleared["generation"])
    return {"status": "ok", "cleared": bool(cleared)}


@router.get("/suggestions/{dataset_id}", response_model=ChatSuggestionsResponse)
def get_suggestions(dataset_id: str, owner: str = Depends(workspace_identity)):
    authorize(dataset_id, owner)
    key = f"explorer:v1:suggestions:{dataset_id}"
    cached = workspace_store.get(key)
    if cached is None:
        cached = chat_service.generate_suggestions(dataset_id)
        workspace_store.put(key, cached, settings.chat_cache_ttl_seconds)
    return ChatSuggestionsResponse(dataset_id=dataset_id, suggestions=cached)


@router.get("/status/{dataset_id}", response_model=DatasetStatusResponse)
def get_status(dataset_id: str, owner: str = Depends(workspace_identity)):
    metadata = authorize(dataset_id, owner)
    return DatasetStatusResponse(**chat_service.get_dataset_status(dataset_id, metadata=metadata))

class BranchRequest(BaseModel):
    dataset_id: str
    session_id: str = Field(default="default", max_length=128)
    message_id: str = Field(max_length=128)

@router.post("/branch")
def branch_chat(request: BranchRequest, owner: str = Depends(workspace_identity)):
    authorize(request.dataset_id, owner)
    source = conversation_store.scope(owner, request.dataset_id, request.session_id)
    branch_id = uuid.uuid4().hex
    destination = conversation_store.scope(owner, request.dataset_id, branch_id)
    if not conversation_store.branch(source, destination, request.message_id):
        raise HTTPException(404, "The selected reply is no longer in this conversation.")
    return {"session_id": branch_id}
