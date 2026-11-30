"""Durable scoped turns, working state and bounded episodic recall."""

import time
import uuid

from loguru import logger

from app.config import settings
from app.models.schemas import ChatMessage
from app.services import vector_store, workspace_store

_MAX_TURNS = 100
_FULL_TURNS = 15


def _prefix(owner: str, dataset_id: str) -> str:
    return f"explorer:v1:memory:{{{dataset_id}}}:" + workspace_store.digest(owner) + ":"


def scope(owner: str, dataset_id: str, session_id: str) -> str:
    return _prefix(owner, dataset_id) + workspace_store.digest(session_id)


def read(key: str) -> dict:
    return workspace_store.get(key) or {"version": "", "generation": "", "turns": [], "working": None}


def history(key: str) -> list[ChatMessage]:
    return [
        ChatMessage.model_validate(message)
        for turn in read(key)["turns"]
        for message in (turn["user"], turn["assistant"])
    ]


def clear(key: str) -> dict | None:
    while True:
        current = read(key)
        generation = uuid.uuid4().hex
        cleared = {"version": generation, "generation": generation, "turns": [], "working": None}
        if workspace_store.compare_and_set(key, current["version"], cleared, settings.chat_memory_ttl_seconds):
            return current if current["turns"] else None


def append(
    key: str, generation: str, user: ChatMessage, assistant: ChatMessage, working: dict | None,
    *, guard=None, snapshot: dict | None = None,
):
    current = snapshot if snapshot is not None else read(key)
    persistent_assistant = assistant.model_dump(mode="json")
    for field in ("table", "chart"):
        if len(workspace_store.encode(persistent_assistant[field])) > 64_000:
            persistent_assistant[field] = None
    while True:
        if current["generation"] != generation:
            return False
        turns = [*current["turns"], {
            "user": user.model_dump(mode="json"),
            "assistant": persistent_assistant,
            "expires": int(time.time()) + settings.chat_memory_ttl_seconds,
        }][-_MAX_TURNS:]
        if len(turns) > _FULL_TURNS:
            old = turns[-_FULL_TURNS - 1]
            turns[-_FULL_TURNS - 1] = {
                **old, "assistant": {**old["assistant"], "table": None, "chart": None, "used_chunks": []},
            }
        next_record = {
            "version": uuid.uuid4().hex,
            "generation": generation,
            "turns": turns,
            "working": working or current["working"],
        }
        saved = workspace_store.compare_and_set(
            key, current["version"], next_record, settings.chat_memory_ttl_seconds, guard=guard,
        )
        if saved is not False:
            return saved is True
        current = read(key)


def context(record: dict) -> str:
    turns = record["turns"]
    recent = turns[-5:]
    older = turns[:-5]
    # Compact older turns into original instructions, operations and outcomes, preserving exact values.
    compressed = []
    for turn in older[-20:]:
        user, assistant = turn["user"], turn["assistant"]
        evidence = assistant.get("evidence") or {}
        operation = evidence.get("operation") or {}
        outcome = assistant.get("numerical_results") or {}
        compressed.append(
            f"Question: {user['content'][:200]}; operation: {workspace_store.encode(operation)[:240]}; "
            f"outcome: {workspace_store.encode(outcome)[:160] if outcome else assistant['content'][:140]}"
        )
    return "\n".join([
        *compressed,
        *(f"User: {t['user']['content'][:450]}\nAssistant: {t['assistant']['content'][:650]}" for t in recent),
    ])[-4800:]


def remember_episode(owner: str, dataset_id: str, key: str, generation: str, turn_id: str, text: str) -> None:
    try:
        record = read(key)
        if record["generation"] != generation:
            return
        turn = next((turn for turn in reversed(record["turns"]) if turn["assistant"]["id"] == turn_id), None)
        if turn:
            vector_store.save_episode(owner, dataset_id, key, turn_id, turn["expires"], text, generation=generation)
    except Exception:
        logger.warning("Conversation semantic indexing unavailable", dataset_id=dataset_id)


def recall(owner: str, dataset_id: str, query: str, current: dict) -> str:
    recent_ids = {turn["assistant"]["id"] for turn in current["turns"][-5:]}
    scoped_records = {}
    result = []
    prefix = _prefix(owner, dataset_id)
    for hit in vector_store.search_episodes(owner, dataset_id, query):
        key = hit.get("scope", "")
        turn_id = hit.get("turn_id")
        if not key.startswith(prefix) or not turn_id or turn_id in recent_ids:
            continue
        if key not in scoped_records:
            scoped_records[key] = read(key)
        for turn in reversed(scoped_records[key]["turns"]):
            if turn["assistant"]["id"] == turn_id and turn["expires"] > time.time():
                result.append(f"Past question: {turn['user']['content'][:350]}\nPast result: {turn['assistant']['content'][:450]}")
                break
        if len(result) >= 3:
            break
    return "\n".join(result)


def purge_dataset(owner: str, dataset_id: str) -> None:
    workspace_store.delete_prefix(_prefix(owner, dataset_id))
    vector_store.delete_episodes(dataset_id)

def branch(source: str, destination: str, message_id: str) -> bool:
    original = read(source)
    index = next((i for i, turn in enumerate(original["turns"]) if turn["assistant"]["id"] == message_id), None)
    if index is None:
        return False
    turns = original["turns"][:index + 1]
    working = original["working"]
    if working and not any(turn["assistant"]["id"] == working["turn_id"] for turn in turns):
        working = None
    if working is None:
        for turn in reversed(turns):
            assistant = turn["assistant"]
            evidence = assistant.get("evidence") or {}
            operation = evidence.get("operation") or {}
            if evidence.get("status") in {"verified", "interpreted"} and operation.get("kind") in {"metric", "group", "rank", "compare", "rows"}:
                working = {**operation, "dataset_id": evidence["dataset_id"], "turn_id": assistant["id"], "reference": None}
                break
    generation = uuid.uuid4().hex
    return workspace_store.compare_and_set(destination, "", {
        "version": generation, "generation": generation, "turns": turns, "working": working,
    }, settings.chat_memory_ttl_seconds) is True
