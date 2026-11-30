"""Small scoped records backed by Upstash Redis or a local SQLite WAL."""

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.services import dataset_store


def digest(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def encode(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


@lru_cache(maxsize=8)
def _initialize(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=5) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS records (key TEXT PRIMARY KEY, value TEXT NOT NULL, expires REAL)")
        db.execute("CREATE INDEX IF NOT EXISTS records_expiry ON records(expires)")


@contextmanager
def _db():
    path = str(Path(dataset_store._writable_path(settings.storage_dir)) / "workspace.sqlite3")
    _initialize(path)
    db = sqlite3.connect(path, timeout=5)
    try:
        with db:
            yield db
    finally:
        db.close()


def get(key: str):
    redis = dataset_store._redis_client()
    if redis is not None:
        value = redis.get(key)
        return json.loads(value) if isinstance(value, str) else value
    with _db() as db:
        row = db.execute(
            "SELECT value FROM records WHERE key=? AND (expires IS NULL OR expires>?)",
            (key, time.time()),
        ).fetchone()
    return json.loads(row[0]) if row else None


def put(key: str, value, ttl: int | None = None) -> None:
    payload = encode(value)
    redis = dataset_store._redis_client()
    if redis is not None:
        redis.set(key, payload, ex=ttl)
        return
    with _db() as db:
        db.execute("DELETE FROM records WHERE expires<=?", (time.time(),))
        db.execute(
            "INSERT OR REPLACE INTO records VALUES (?, ?, ?)",
            (key, payload, time.time() + ttl if ttl else None),
        )


def delete(*keys: str) -> None:
    redis = dataset_store._redis_client()
    if redis is not None:
        redis.delete(*keys)
        return
    with _db() as db:
        db.executemany("DELETE FROM records WHERE key=?", [(key,) for key in keys])


def claim(key: str, value: dict, ttl: int) -> bool:
    redis = dataset_store._redis_client()
    if redis is not None:
        return bool(redis.set(key, encode(value), ex=ttl, nx=True))
    with _db() as db:
        now = time.time()
        db.execute("DELETE FROM records WHERE key=? AND expires<=?", (key, now))
        return bool(db.execute(
            "INSERT OR IGNORE INTO records VALUES (?, ?, ?)", (key, encode(value), now + ttl)
        ).rowcount)


# Compare the record version in the store itself so multiple workers cannot lose turns.
_COMPARE_AND_SET = """
if #KEYS > 1 and redis.call('EXISTS', KEYS[2]) == 0 then return -1 end
local raw = redis.call('GET', KEYS[1])
local version = ''
if raw then version = cjson.decode(raw)['version'] end
if version ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', tonumber(ARGV[3]))
return 1
"""


def compare_and_set(key: str, version: str, value: dict, ttl: int, *, guard: str | None = None) -> bool | None:
    redis = dataset_store._redis_client()
    payload = encode(value)
    if redis is not None:
        result = redis.eval(_COMPARE_AND_SET, [key, guard] if guard else [key], [version, payload, str(ttl)])
        return None if int(result) == -1 else bool(int(result))
    with _db() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        if guard and not db.execute(
            "SELECT 1 FROM records WHERE key=? AND (expires IS NULL OR expires>?)", (guard, now)
        ).fetchone():
            return None
        row = db.execute(
            "SELECT value FROM records WHERE key=? AND expires>?", (key, now)
        ).fetchone()
        current = json.loads(row[0])["version"] if row else ""
        if current != version:
            return False
        db.execute("DELETE FROM records WHERE expires<=?", (now,))
        db.execute("INSERT OR REPLACE INTO records VALUES (?, ?, ?)", (key, payload, now + ttl))
        return True


def release(key: str, version: str) -> None:
    redis = dataset_store._redis_client()
    if redis is not None:
        redis.eval(
            "local raw=redis.call('GET',KEYS[1]); "
            "if raw and cjson.decode(raw)['version']==ARGV[1] then return redis.call('DEL',KEYS[1]) end",
            [key], [version],
        )
        return
    with _db() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT value FROM records WHERE key=?", (key,)).fetchone()
        if row and json.loads(row[0])["version"] == version:
            db.execute("DELETE FROM records WHERE key=?", (key,))


def metadata_key(dataset_id: str) -> str:
    return f"explorer:v1:dataset:{{{dataset_id}}}"


def dataset_metadata(dataset_id: str) -> dict | None:
    return get(metadata_key(dataset_id))

def delete_prefix(prefix: str) -> None:
    redis = dataset_store._redis_client()
    if redis is not None:
        cursor = 0
        while True:
            cursor, keys = redis.scan(cursor, match=prefix + "*", count=100)
            if keys:
                redis.delete(*keys)
            if int(cursor) == 0:
                return
    else:
        with _db() as db:
            db.execute("DELETE FROM records WHERE key>=? AND key<?", (prefix, prefix + "~"))
