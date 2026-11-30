"""Browser workspace identity and dataset authorization."""

import re
import secrets

from fastapi import HTTPException, Request, Response

from app.config import settings
from app.services import dataset_store, workspace_store

COOKIE = "explorer_workspace"
_ID = re.compile(r"[0-9a-f]{12}")


def workspace_identity(request: Request, response: Response) -> str:
    token = request.headers.get("X-Workspace-Key") or request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[0-9a-f]{64}", token):
        token = secrets.token_hex(32)
        response.set_cookie(
            COOKIE, token, httponly=True, samesite="lax",
            secure=request.url.scheme == "https", max_age=365 * 24 * 60 * 60,
        )
    return workspace_store.digest(token)


def authorize(dataset_id: str, owner: str) -> dict:
    if not _ID.fullmatch(dataset_id):
        raise HTTPException(404, "Dataset not found.")
    metadata = workspace_store.dataset_metadata(dataset_id)
    if metadata is not None:
        if secrets.compare_digest(metadata["owner"], owner):
            return metadata
    elif settings.allow_legacy_datasets and dataset_store.dataset_exists(dataset_id):
        return {"owner": owner, "dataset_id": dataset_id, "related": [], "legacy": True}
    raise HTTPException(404, "Dataset not found.")
