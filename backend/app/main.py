import os
import sys
import tempfile

# Force non-interactive matplotlib backend (prevents GUI init hang on headless server)
os.environ["MPLBACKEND"] = "Agg"
os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "matplotlib"))

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import settings
from app.routers import upload, eda, chat, studio
from app.services import embedding_service

if settings.structured_logs:
    logger.remove()
    logger.add(sys.stderr, serialize=True, backtrace=False, diagnose=False)


async def _warm_embedding_model():
    try:
        await asyncio.to_thread(embedding_service.get_embedding_model)
    except Exception:
        logger.warning("FastEmbed warmup did not complete")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("AI Dataset Explorer backend started.")
    if not os.environ.get("VERCEL") and os.environ.get("SKIP_EMBEDDING_WARMUP") != "1":
        asyncio.create_task(_warm_embedding_model())
    yield
    logger.info("AI Dataset Explorer backend shutting down.")


app = FastAPI(
    title="AI Dataset Explorer API",
    description="Auto-EDA + AI insights over uploaded datasets",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(eda.router)
app.include_router(chat.router)
app.include_router(studio.router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "storage": "redis" if settings.use_redis else "filesystem",
    }
