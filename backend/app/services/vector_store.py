"""
vector_store.py — Qdrant vector database service for dataset-isolated RAG.
Stores document chunks, statistics, and metadata per dataset.
Supports local persistent storage, in-memory mode, or remote Qdrant instances.
"""

import os
import atexit
import time
import uuid
from threading import Lock
from typing import List, Dict, Any, Optional
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct, Filter, FieldCondition, MatchValue, Range, FilterSelector
from loguru import logger
from app.config import settings
from app.services import embedding_service

_client_instance: Optional[QdrantClient] = None
_client_lock = Lock()
_episode_write_lock = Lock()


def get_qdrant_client() -> QdrantClient:
    """Return a singleton QdrantClient instance."""
    global _client_instance
    if _client_instance is not None:
        return _client_instance
    with _client_lock:
        if _client_instance is None:
            _client_instance = _new_client()
    return _client_instance


def _new_client() -> QdrantClient:
    if settings.qdrant_url:
        logger.info(f"Connecting to remote Qdrant at {settings.qdrant_url}")
        return QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key or None,
            timeout=10,
        )
    elif settings.qdrant_path:
        os.makedirs(settings.qdrant_path, exist_ok=True)
        logger.info(f"Using local persistent Qdrant at {settings.qdrant_path}")
        return QdrantClient(path=settings.qdrant_path, force_disable_check_same_thread=True)
    else:
        # Default: persistent local directory under storage_dir/qdrant
        local_dir = os.path.join(settings.storage_dir, "qdrant_db")
        try:
            os.makedirs(local_dir, exist_ok=True)
            logger.info(f"Using local file-backed Qdrant at {local_dir}")
            return QdrantClient(path=local_dir, force_disable_check_same_thread=True)
        except Exception as e:
            logger.warning(f"Could not open path-based Qdrant ({e}); falling back to in-memory mode.")
            return QdrantClient(":memory:")


@atexit.register
def _close_client() -> None:
    if _client_instance is not None:
        _client_instance.close()


def get_collection_name(dataset_id: str) -> str:
    """Format a consistent, valid collection name for the dataset."""
    clean_id = "".join(c for c in dataset_id if c.isalnum() or c == "_")
    return f"ds_{clean_id}"


def ensure_collection(dataset_id: str) -> str:
    """Ensure that the Qdrant collection for the dataset exists."""
    client = get_qdrant_client()
    collection_name = get_collection_name(dataset_id)
    dim = embedding_service.get_embedding_dimension()

    try:
        exists = client.collection_exists(collection_name)
        if not exists:
            client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )
            logger.info(f"Created Qdrant collection: {collection_name} (dim={dim})")
    except Exception as e:
        logger.error(f"Error ensuring collection {collection_name}: {e}")
        # Try creating anyway in case check failed
        try:
            client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )
        except Exception:
            pass

    return collection_name


def dataset_is_indexed(dataset_id: str) -> bool:
    """Check if the dataset's collection exists and has indexed points."""
    try:
        client = get_qdrant_client()
        collection_name = get_collection_name(dataset_id)
        if not client.collection_exists(collection_name):
            return False
        info = client.get_collection(collection_name)
        return (info.points_count or 0) > 0
    except Exception as e:
        logger.warning(f"Failed to check indexed status for {dataset_id}: {e}")
        return False


def index_documents(dataset_id: str, documents: List[Dict[str, Any]]) -> int:
    """
    Embed and upsert documents into the dataset's Qdrant collection.
    Each document is expected to have:
      - 'text': str
      - 'metadata': dict with dataset_id, document_id, document_type, source, etc.
    Uses document_id for deterministic point IDs to prevent duplicate points.
    """
    if not documents:
        return 0

    client = get_qdrant_client()
    collection_name = ensure_collection(dataset_id)

    batch_size = 100
    for start in range(0, len(documents), batch_size):
        batch = documents[start:start + batch_size]
        vectors = embedding_service.embed_documents([doc["text"] for doc in batch])
        points = []
        for doc, vector in zip(batch, vectors):
            metadata = doc.get("metadata") or {}
            document_id = metadata.get("document_id") or f"{dataset_id}_{doc['text'][:60]}"
            points.append(PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_DNS, document_id)),
                vector=vector,
                payload={**metadata, "text": doc["text"], "dataset_id": dataset_id},
            ))
        client.upsert(collection_name=collection_name, points=points)

    logger.info(f"Indexed {len(documents)} points into collection {collection_name}")
    return len(documents)


def search_dataset(
    dataset_id: str,
    query: str,
    top_k: Optional[int] = None,
    score_threshold: Optional[float] = None,
    document_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Retrieve top-K most relevant chunks filtered by dataset_id with score thresholding.
    Section 19.E & 19.F:
      - Filters strictly by dataset_id
      - Applies RAG_SCORE_THRESHOLD (default 0.35)
      - Returns hits with similarity score and metadata
    """
    effective_top_k = top_k if top_k is not None else settings.rag_top_k
    threshold = score_threshold if score_threshold is not None else settings.rag_score_threshold

    try:
        client = get_qdrant_client()
        collection_name = get_collection_name(dataset_id)

        # Check if collection exists
        if not client.collection_exists(collection_name):
            logger.warning(f"Collection {collection_name} not found in Qdrant")
            return []

        query_vector = embedding_service.embed_query(query)

        # Dataset-isolation filter + optional document_type filter
        filter_conditions = [
            FieldCondition(
                key="dataset_id",
                match=MatchValue(value=dataset_id),
            )
        ]
        if document_type:
            filter_conditions.append(
                FieldCondition(
                    key="document_type",
                    match=MatchValue(value=document_type),
                )
            )

        query_filter = Filter(must=filter_conditions)

        # Search with score_threshold supported directly by Qdrant
        if hasattr(client, "query_points"):
            results = client.query_points(
                collection_name=collection_name,
                query=query_vector,
                limit=effective_top_k,
                query_filter=query_filter,
                score_threshold=threshold,
                with_payload=True,
            ).points
        else:
            results = client.search(
                collection_name=collection_name,
                query_vector=query_vector,
                limit=effective_top_k,
                query_filter=query_filter,
                score_threshold=threshold,
                with_payload=True,
            )

        hits = []
        for r in results:
            payload = getattr(r, "payload", {}) or {}
            score = round(float(getattr(r, "score", 0.0)), 4)
            # Extra safeguard for score threshold
            if score >= threshold:
                hits.append(
                    {
                        "text": payload.get("text", ""),
                        "score": score,
                        "metadata": payload,
                    }
                )

        return hits
    except Exception as e:
        logger.error(f"Error searching Qdrant for {dataset_id}: {e}")
        return []


def delete_dataset_vectors(dataset_id: str) -> bool:
    """Delete the dataset's Qdrant collection."""
    try:
        client = get_qdrant_client()
        collection_name = get_collection_name(dataset_id)
        client.delete_collection(collection_name)
        logger.info(f"Deleted Qdrant collection {collection_name}")
        return True
    except Exception as e:
        logger.warning(f"Could not delete collection {dataset_id}: {e}")
        return False


def _episode_collection(dataset_id: str) -> str:
    return "memory_" + get_collection_name(dataset_id)


def save_episode(owner: str, dataset_id: str, scope: str, turn_id: str, expires: int, text: str, *, generation=""):
    from app.services import workspace_store

    client = get_qdrant_client()
    collection = _episode_collection(dataset_id)
    vector = embedding_service.embed_query(text[:1600])
    with _episode_write_lock:
        if not workspace_store.dataset_metadata(dataset_id):
            return
        if not client.collection_exists(collection):
            try:
                client.create_collection(collection, vectors_config=VectorParams(
                    size=embedding_service.get_embedding_dimension(), distance=Distance.COSINE,
                ))
            except Exception:
                if not client.collection_exists(collection):
                    raise
        client.upsert(collection, points=[PointStruct(
            id=turn_id, vector=vector,
            payload={"owner": owner, "scope": scope, "turn_id": turn_id, "expires": expires, "generation": generation},
        )])
        if workspace_store.claim(f"explorer:v1:episode-cleanup:{dataset_id}", {"active": True}, 3600):
            client.delete(collection, points_selector=FilterSelector(filter=Filter(must=[
                FieldCondition(key="expires", range=Range(lte=time.time())),
            ])))


def search_episodes(owner: str, dataset_id: str, query: str) -> list[dict]:
    client = get_qdrant_client()
    collection = _episode_collection(dataset_id)
    if not client.collection_exists(collection):
        return []
    points = client.query_points(
        collection, query=embedding_service.embed_query(query), limit=12, with_payload=True,
        score_threshold=settings.rag_score_threshold, query_filter=Filter(must=[
            FieldCondition(key="owner", match=MatchValue(value=owner)),
            FieldCondition(key="expires", range=Range(gt=time.time())),
        ]),
    ).points
    return [point.payload or {} for point in points]


def delete_episodes(dataset_id: str) -> None:
    try:
        with _episode_write_lock:
            get_qdrant_client().delete_collection(_episode_collection(dataset_id))
    except Exception:
        logger.warning("Could not remove semantic episode collection", dataset_id=dataset_id)


def delete_episode_scope(dataset_id: str, scope: str, generation: str) -> None:
    try:
        with _episode_write_lock:
            client = get_qdrant_client()
            collection = _episode_collection(dataset_id)
            if client.collection_exists(collection):
                client.delete(collection, points_selector=FilterSelector(filter=Filter(must=[
                    FieldCondition(key="scope", match=MatchValue(value=scope)),
                    FieldCondition(key="generation", match=MatchValue(value=generation)),
                ])))
    except Exception:
        logger.warning("Could not remove semantic episode scope", dataset_id=dataset_id)
