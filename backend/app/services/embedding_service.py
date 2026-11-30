"""Bounded, shared FastEmbed inference in a single embedding space."""

import hashlib
from collections import OrderedDict
from threading import Lock

from loguru import logger

_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
_EMBEDDING_DIM = 384
_CACHE_SIZE = 2048
_model_instance = None
_model_lock = Lock()
_cache_lock = Lock()
_embedding_cache: OrderedDict[str, list[float]] = OrderedDict()


def get_embedding_model():
    global _model_instance
    if _model_instance is None:
        with _model_lock:
            if _model_instance is None:
                from fastembed import TextEmbedding

                logger.info("Loading FastEmbed model {}", _MODEL_NAME)
                _model_instance = TextEmbedding(model_name=_MODEL_NAME)
    return _model_instance


def get_embedding_dimension() -> int:
    return _EMBEDDING_DIM


def embed_documents(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    keys = [hashlib.sha256(text.encode()).hexdigest() for text in texts]
    resolved = {}
    missing = {}
    with _cache_lock:
        for key, text in zip(keys, texts):
            if key in _embedding_cache:
                resolved[key] = _embedding_cache[key]
                _embedding_cache.move_to_end(key)
            else:
                missing[key] = text

    if missing:
        vectors = list(get_embedding_model().embed(list(missing.values())))
        if len(vectors) != len(missing) or any(len(vector) != _EMBEDDING_DIM for vector in vectors):
            raise RuntimeError("Embedding provider returned an incompatible vector batch.")
        computed = {
            key: vector.tolist() if hasattr(vector, "tolist") else list(vector)
            for key, vector in zip(missing, vectors)
        }
        resolved.update(computed)
        with _cache_lock:
            _embedding_cache.update(computed)
            for key in computed:
                _embedding_cache.move_to_end(key)
            while len(_embedding_cache) > _CACHE_SIZE:
                _embedding_cache.popitem(last=False)
    return [resolved[key] for key in keys]


def embed_query(query: str) -> list[float]:
    return embed_documents([query])[0]
