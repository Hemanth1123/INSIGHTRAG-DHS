from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import sys
from time import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.config import settings
from app.main import app
from app.models.schemas import ChatMessage
from app.services import chat_service, conversation_store, dataset_store, embedding_service
from app.services import gemini_client, vector_store, verified_query, workspace_store
from app.services.workspace_identity import COOKIE

SALES = b"Order_ID,Revenue,Region,Year\n1,10,North,2024\n2,30,North,2025\n3,100,South,2025\n4,20,South,2024\n5,7,West,2025\n"


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path / "data"))
    monkeypatch.setattr(settings, "reports_dir", str(tmp_path / "reports"))
    monkeypatch.setattr(dataset_store, "_redis_client", lambda: None)
    monkeypatch.setattr(chat_service, "ensure_dataset_indexed", lambda *args: True)
    monkeypatch.setattr(conversation_store, "remember_episode", lambda *args: None)
    qdrant = QdrantClient(":memory:")
    monkeypatch.setattr(vector_store, "_client_instance", qdrant)
    yield TestClient(app)
    qdrant.close()


def upload(client, filename="sales.csv", data=SALES, staged=False):
    response = client.post(
        "/api/dataset/upload", params={"for_modeling": staged},
        files={"file": (filename, data, "text/csv")},
    )
    assert response.status_code == 200, response.text
    return response.json()["dataset_id"]


def ask(client, dataset_id, text, session="default"):
    response = client.post("/api/chat/query", json={
        "dataset_id": dataset_id, "message": text, "session_id": session,
    })
    assert response.status_code == 200, response.text
    return response.json()


def test_direct_calculations_cache_and_fail_closed(workspace, monkeypatch):
    dataset_id = upload(workspace)

    def forbidden(*args, **kwargs):
        raise AssertionError("A direct calculation must bypass the AI and vector APIs.")

    monkeypatch.setattr(gemini_client, "stream_chat_text", forbidden)
    monkeypatch.setattr(vector_store, "search_dataset", forbidden)
    original_load = dataset_store.load_dataframe
    loads = []

    def load(dataset_id):
        loads.append(dataset_id)
        return original_load(dataset_id)

    monkeypatch.setattr(dataset_store, "load_dataframe", load)
    first = ask(workspace, dataset_id, "What is the total Revenue?")
    second = ask(workspace, dataset_id, "Calculate sum of Revenue")
    assert first["numerical_results"] == second["numerical_results"] == {"Sum of Revenue": 167}
    assert first["evidence"]["status"] == "verified" and not first["evidence"]["cache_hit"]
    assert second["evidence"]["cache_hit"] and loads == [dataset_id]
    filtered = ask(workspace, dataset_id, "Average Revenue where Year >= 2025 and Region = North")
    assert filtered["numerical_results"] == {"Mean of Revenue": 30}
    assert filtered["evidence"]["rows_considered"] == 1
    assert len(filtered["evidence"]["operation"]["filters"]) == 2
    for question in (
        "Average Revenue where Year >= 2025 or Region = North",
        "Average Revenue excluding North",
        "Average Region",
        "Show total Revenue after 2024",
        "What about the median interest rate?",
    ):
        result = ask(workspace, dataset_id, question)
        assert result["evidence"]["status"] == "unresolved", question
        assert result["numerical_results"] is None, question
    count = ask(workspace, dataset_id, "How many rows are there")
    assert count["numerical_results"] == {"Rows": 5}
    assert count["evidence"]["engine"] == "dataset_metadata"


def test_restart_working_state_and_scoped_history(workspace):
    dataset_id = upload(workspace)
    first = ask(workspace, dataset_id, "Average Revenue by Region where Year >= 2025", "report")
    assert first["table"]["rows"][0]["Region"] == "South"
    token = workspace.cookies.get(COOKIE)
    scope = conversation_store.scope(workspace_store.digest(token), dataset_id, "report")
    env = {
        **os.environ, "STORAGE_DIR": settings.storage_dir, "REPORTS_DIR": settings.reports_dir,
        "UPSTASH_REDIS_REST_URL": "", "UPSTASH_REDIS_REST_TOKEN": "",
    }
    persisted = subprocess.check_output([
        sys.executable, "-B", "-c",
        "import json,sys; from app.services.conversation_store import read; print(json.dumps(read(sys.argv[1])['working']))",
        scope,
    ], env=env, text=True)
    assert json.loads(persisted)["turn_id"] == first["message_id"]
    workspace_store._initialize.cache_clear()
    reopened = TestClient(app, cookies={COOKIE: token})
    follow = ask(reopened, dataset_id, "What about North?", "report")
    assert follow["numerical_results"] == {"Mean of Revenue": 30}
    assert follow["evidence"]["operation"]["parent_turn"] == first["message_id"]
    assert follow["evidence"]["status"] == "verified"
    reused = ask(reopened, dataset_id, "Count rows with the same filters", "report")
    assert reused["numerical_results"] == {"Rows": 1}
    assert reused["evidence"]["operation"]["parent_turn"] == follow["message_id"]
    other = ask(reopened, dataset_id, "What about North?", "separate")
    assert other["evidence"]["status"] == "unresolved"
    assert reopened.delete(f"/api/chat/history/{dataset_id}?session_id=report").json()["cleared"]
    assert reopened.get(f"/api/chat/history/{dataset_id}?session_id=report").json() == []
    assert ask(reopened, dataset_id, "What about North?", "report")["evidence"]["status"] == "unresolved"


def test_rank_pronoun_uses_same_operation_without_overclaiming(workspace):
    dataset_id = upload(workspace)
    implicit = ask(workspace, dataset_id, "Which Region has the highest Revenue?")
    assert implicit["evidence"]["status"] == "interpreted"
    follow = ask(workspace, dataset_id, "How does it compare to the North region?")
    assert follow["numerical_results"] == {"Difference": 80}
    assert follow["evidence"]["status"] == "interpreted"
    explicit = ask(workspace, dataset_id, "Which Region has the highest total Revenue?")
    assert explicit["evidence"]["status"] == "verified"
    follow = ask(workspace, dataset_id, "How does it compare to the North region?")
    assert follow["evidence"]["operation"]["parent_turn"] == explicit["message_id"]
    assert follow["evidence"]["status"] == "verified"


def test_workspace_isolation_dedup_and_related_table_selection(workspace):
    dataset_id = upload(workspace)
    assert upload(workspace, "duplicate.csv") == dataset_id
    independent = TestClient(app)
    guess = f"/api/dataset/{dataset_id}"
    endpoints = [
        (f"{guess}/status", "GET"), (f"{guess}/eda", "GET"),
        (f"{guess}/executive-summary", "GET"), (guess, "DELETE"),
        (f"/api/chat/history/{dataset_id}", "GET"),
        (f"/api/chat/suggestions/{dataset_id}", "GET"),
    ]
    for url, method in endpoints:
        assert independent.request(method, url).status_code == 404
    assert independent.post("/api/chat/query", json={"dataset_id": dataset_id, "message": "sum Revenue"}).status_code == 404
    foreign_id = upload(independent)
    assert foreign_id != dataset_id
    stores = upload(workspace, "stores.csv", b"Region,Employees\nNorth,3\nSouth,4\nWest,2\n", True)
    joins = [{"right_id": stores, "left_key": "Region", "right_key": "Region", "how": "left"}]
    model = workspace.post("/api/dataset/model", json={"left_id": dataset_id, "joins": joins})
    assert model.status_code == 200, model.text
    model_id = model.json()["dataset_id"]
    result = ask(workspace, model_id, 'Sum Employees in table "stores.csv"')
    assert result["evidence"]["dataset_id"] == stores
    assert result["numerical_results"] == {"Sum of Employees": 9}
    follow = ask(workspace, model_id, "And the average?")
    assert follow["evidence"]["dataset_id"] == stores and follow["numerical_results"] == {"Mean of Employees": 3}
    unowned = workspace.post("/api/dataset/model", json={"left_id": foreign_id, "joins": joins})
    assert unowned.status_code == 404
    assert workspace.delete(f"/api/dataset/{dataset_id}").status_code == 200
    assert workspace.get(f"/api/chat/history/{dataset_id}").status_code == 404


@pytest.mark.parametrize("backend", ["sqlite", "redis"])
def test_concurrent_turn_updates_and_inflight_clear(workspace, monkeypatch, backend):
    if backend == "redis":
        import fakeredis
        import httpx
        from upstash_redis import Redis

        engine = fakeredis.FakeRedis(decode_responses=True)

        def rest(request):
            command = json.loads(request.content)
            result = engine.execute_command(*command)
            if result is True:
                result = "OK"
            return httpx.Response(200, json={"result": result})

        redis = Redis("https://redis.test", "test", rest_encoding=None, rest_retries=0)
        redis._http._client.close()
        redis._http._client = httpx.Client(transport=httpx.MockTransport(rest))
        monkeypatch.setattr(dataset_store, "_redis_client", lambda: redis)
    key = conversation_store.scope("owner-a", "dataset-a", "session-a")
    guard = workspace_store.metadata_key("dataset-a")
    workspace_store.put(guard, {"owner": "owner-a"})
    initial = conversation_store.read(key)

    def write(n):
        user = ChatMessage(id=f"user-{n}", role="user", content=f"question {n}", timestamp="")
        bot = ChatMessage(id=f"bot-{n}", role="assistant", content=f"answer {n}", timestamp="")
        return conversation_store.append(key, initial["generation"], user, bot, None, guard=guard, snapshot=initial)

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert all(pool.map(write, range(12)))
    assert len(conversation_store.history(key)) == 24
    assert conversation_store.clear(key)
    assert not write(99)
    assert conversation_store.history(key) == []
    current = conversation_store.read(key)
    workspace_store.delete(guard)
    user = ChatMessage(id="u", role="user", content="question", timestamp="")
    bot = ChatMessage(id="a", role="assistant", content="answer", timestamp="")
    assert not conversation_store.append(key, current["generation"], user, bot, None, guard=guard)
    assert conversation_store.history(key) == []


def test_semantic_episode_filters_and_deleted_memory(workspace, monkeypatch):
    qdrant = QdrantClient(":memory:")
    monkeypatch.setattr(vector_store, "_client_instance", qdrant)
    monkeypatch.setattr(embedding_service, "embed_query", lambda text: [1.0] + [0.0] * 383)
    ds = "000000000001"
    owner = "my-owner"
    workspace_store.put(workspace_store.metadata_key(ds), {"owner": owner})
    scope = conversation_store.scope(owner, ds, "other-session")
    user = ChatMessage(id=str(uuid4()), role="user", content="inventory notes", timestamp="")
    bot = ChatMessage(id=str(uuid4()), role="assistant", content="Seasonal demand observation", timestamp="")
    assert conversation_store.append(scope, "", user, bot, None)
    vector_store.save_episode(owner, ds, scope, bot.id, int(time()) + 100, user.content)
    foreign_scope = conversation_store.scope("foreign", ds, "other-session")
    vector_store.save_episode("foreign", ds, foreign_scope, str(uuid4()), int(time()) + 100, "private")
    expired_id = str(uuid4())
    vector_store.save_episode(owner, ds, scope, expired_id, int(time()) - 10, "expired")
    hits = vector_store.search_episodes(owner, ds, "inventory")
    assert [p["turn_id"] for p in hits] == [bot.id]
    assert "Seasonal demand observation" in conversation_store.recall(owner, ds, "inventory", {"turns": []})
    cleared = conversation_store.clear(scope)
    assert not conversation_store.recall(owner, ds, "inventory", {"turns": []})
    current = conversation_store.read(scope)
    new = ChatMessage(id=str(uuid4()), role="assistant", content="New notes", timestamp="")
    assert conversation_store.append(scope, current["generation"], user, new, None)
    vector_store.save_episode(owner, ds, scope, new.id, int(time()) + 100, "new notes", generation=current["generation"])
    vector_store.delete_episode_scope(ds, scope, cleared["generation"])
    assert [hit["turn_id"] for hit in vector_store.search_episodes(owner, ds, "inventory")] == [new.id]


def test_token_stream_and_numerical_guard(workspace, monkeypatch):
    dataset_id = upload(workspace)
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(vector_store, "search_episodes", lambda *args: [])

    def provider(prompt, instruction, emit, reasoning):
        assert '"question"' in prompt and reasoning
        emit("The schema describes ")
        emit("43")
        emit(".28% as a share.")
        return "The schema describes 43.28% as a share."

    monkeypatch.setattr(gemini_client, "stream_chat_text", provider)
    response = workspace.post("/api/chat/stream", json={
        "dataset_id": dataset_id, "message": "Why does the schema include Region?"
    })
    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[0] == {"type": "delta", "text": "The schema describes "}
    assert "43.28" not in response.text
    assert events[-1]["data"]["evidence"]["status"] == "contextual"
    history = workspace.get(f"/api/chat/history/{dataset_id}").json()
    assert history[-1]["content"] == events[-1]["data"]["answer"]


def test_histogram_does_not_ship_raw_rows():
    import pandas as pd
    df = pd.DataFrame({"Revenue": range(100000)})
    plan = verified_query.compile_operation("Plot a histogram of Revenue", ["Revenue"], None)
    chart = verified_query.execute(df, plan)["chart"]["data"][0]
    assert len(chart["y"]) == 30
    assert sum(chart["y"]) == len(df)


def test_provider_fallback_before_first_token(monkeypatch):
    from requests import HTTPError

    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(settings, "openrouter_fast_model", "fast-test-model")
    monkeypatch.setattr(settings, "openrouter_reasoning_model", "reasoning-test-model")
    monkeypatch.setattr(settings, "openrouter_fallback_model", "fallback-test-model")
    selected = []

    class Stream:
        def __init__(self, model):
            self.model = model

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def raise_for_status(self):
            if self.model == "reasoning-test-model":
                raise HTTPError("rate limit")

        def iter_lines(self, **kwargs):
            yield b'data: {"choices":[{"delta":{"content":"Ready."}}]}'
            yield b"data: [DONE]"

    def post(url, **kwargs):
        model = kwargs["json"]["model"]
        selected.append(model)
        return Stream(model)

    monkeypatch.setattr(gemini_client._http_session, "post", post)
    tokens = []
    assert gemini_client.stream_chat_text("question", "request", tokens.append, reasoning=True) == "Ready."
    assert selected == ["reasoning-test-model", "fallback-test-model"]
    assert tokens == ["Ready."]
    selected.clear()
    gemini_client.stream_chat_text("question", "request", tokens.append, reasoning=False)
    assert selected == ["fast-test-model"]


def test_temporal_filter_and_float_precision():
    import pandas as pd

    data = pd.DataFrame({"Date": pd.to_datetime(["2025-02-01", "2025-02-02", "2025-02-03"]),
                         "Revenue": [1e16, 1.0, -1e16]})
    columns = list(data.columns)
    result = verified_query.execute(data, verified_query.compile_operation("Sum Revenue", columns, None))
    assert result["numerical_results"]["Sum of Revenue"] == 1.0
    invalid = verified_query.compile_operation("Sum Revenue where Date >= 01/02/2025", columns, None)
    with pytest.raises(verified_query.AmbiguousOperation, match="ISO date"):
        verified_query.execute(data, invalid)


def test_long_history_compacts_artifacts_and_expires(workspace, monkeypatch):
    from types import SimpleNamespace

    key = conversation_store.scope("owner", "dataset", "long-session")
    for i in range(21):
        user = ChatMessage(id=f"u{i}", role="user", content=f"Revenue notes for day {i}", timestamp="")
        assistant = ChatMessage(id=f"a{i}", role="assistant", content=f"Outcome {i}", timestamp="",
                                numerical_results={"Revenue": i}, chart={"sample": [i]})
        assert conversation_store.append(key, "", user, assistant, None)
    record = conversation_store.read(key)
    assert len(record["turns"]) == 21
    assert record["turns"][0]["assistant"]["chart"] is None
    assert record["turns"][0]["assistant"]["numerical_results"] == {"Revenue": 0}
    assert "Revenue notes for day 20" in conversation_store.context(record)
    assert '"Revenue":4' in conversation_store.context(record)
    monkeypatch.setattr(workspace_store, "time", SimpleNamespace(time=lambda: time() + settings.chat_memory_ttl_seconds + 1))
    assert conversation_store.read(key)["turns"] == []


def test_record_filter_and_semantic_samples(workspace, monkeypatch):
    dataset_id = upload(workspace, data=b"Order_ID,Region,Revenue\n1,North,7\n1,North,7\n3,South,9\n")
    explicit = ask(workspace, dataset_id, "List rows where Region = South")
    assert explicit["evidence"]["status"] == "verified"
    assert explicit["table"]["rows"] == [{"Order_ID": 3, "Region": "South", "Revenue": 9}]
    workspace_store.put(f"explorer:v1:indexed:{dataset_id}", {"indexed": True})

    def search(*args, **kwargs):
        assert kwargs["document_type"] == "row_context"
        return [{"text": "Southern store sample", "metadata": {"row_indices": [1]}}]

    monkeypatch.setattr(vector_store, "search_dataset", search)
    retrieved = ask(workspace, dataset_id, "Find records related to southern stores.")
    assert retrieved["evidence"]["status"] == "contextual"
    assert retrieved["table"] == explicit["table"]
