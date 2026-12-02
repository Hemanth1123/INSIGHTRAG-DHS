"""Same-origin production entrypoint for the React UI and FastAPI API."""
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse

from app.main import app

DIST = (Path(__file__).resolve().parents[1] / "dist").resolve()


@app.get("/{path:path}", include_in_schema=False)
async def frontend(path: str):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")
    candidate = (DIST / path).resolve()
    if not candidate.is_relative_to(DIST):
        raise HTTPException(status_code=404)
    if candidate.is_file():
        return FileResponse(candidate)
    if path.startswith("assets/"):
        raise HTTPException(status_code=404)
    return FileResponse(DIST / "index.html")
