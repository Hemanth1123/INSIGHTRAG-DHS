"""Reproducible local HTTP benchmark. Uses temporary SQLite/Parquet and a simulated model."""

import argparse
import json
import socket
import threading
from contextlib import nullcontext
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from unittest.mock import patch

import httpx
import numpy as np
import pandas as pd
import uvicorn
from fastapi import FastAPI

from app.config import settings
from app.routers import chat, upload
from app.services import chat_service, conversation_store, dataset_store, gemini_client, vector_store


def summarize(times):
    if len(times) < 2:
        return {"p50_ms": round(times[0], 2), "p95_ms": None} if times else None
    return {
        "p50_ms": round(median(times), 2),
        "p95_ms": round(quantiles(times, n=20, method="inclusive")[18], 2),
        "min_ms": round(min(times), 2),
        "max_ms": round(max(times), 2),
    }


def model(prompt, instruction, delta, **kwargs):
    sleep(0.15)
    delta("The dataset describes ")
    sleep(0.20)
    delta("regional revenue.")
    return "The dataset describes regional revenue."


def benchmark(count: int, *, live_model: bool = False):
    app = FastAPI()
    app.include_router(chat.router)
    app.include_router(upload.router)
    data = pd.DataFrame({
        "Order_ID": np.arange(100_000),
        "Revenue": np.tile([10, 30, 100, 20], 25_000),
        "Region": np.tile(["North", "North", "South", "South"], 25_000),
    })
    key_override = nullcontext() if live_model else patch.object(settings, "openrouter_api_key", "simulation-only")
    model_probe = (
        patch.object(gemini_client, "stream_chat_text", wraps=gemini_client.stream_chat_text)
        if live_model else patch.object(gemini_client, "stream_chat_text", side_effect=model)
    )
    with TemporaryDirectory() as directory, socket.socket() as sock:
        with (
            patch.object(settings, "storage_dir", str(Path(directory) / "datasets")),
            patch.object(settings, "reports_dir", str(Path(directory) / "reports")),
            patch.object(dataset_store, "_redis_client", return_value=None),
            patch.object(chat_service, "ensure_dataset_indexed", return_value=True) as indexing,
            patch.object(conversation_store, "remember_episode", return_value=None),
            key_override, model_probe as provider,
            patch.object(vector_store, "search_episodes", return_value=[]),
        ):
            sock.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
            runner = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            runner.start()
            try:
                for _ in range(500):
                    if server.started:
                        break
                    sleep(.01)
                assert server.started
                url = f"http://127.0.0.1:{sock.getsockname()[1]}"
                with httpx.Client(base_url=url, timeout=10, trust_env=False) as client:
                    uploaded = client.post(
                        "/api/dataset/upload", files={"file": ("benchmark.csv", data.to_csv(index=False), "text/csv")}
                    )
                    uploaded.raise_for_status()
                    dataset_id = uploaded.json()["dataset_id"]
                    timings = {key: [] for key in ("simple", "cached", "first_delta", "complex_complete")}

                    def ask(message, session):
                        started = perf_counter()
                        response = client.post("/api/chat/query", json={
                            "dataset_id": dataset_id, "message": message, "session_id": session,
                        })
                        response.raise_for_status()
                        return (perf_counter() - started) * 1000, response.json()

                    for i in range(count):
                        elapsed, result = ask(f"Sum Revenue where Order_ID >= {i}", "simple")
                        assert result["evidence"]["status"] == "verified" and not result["evidence"]["cache_hit"]
                        timings["simple"].append(elapsed)
                    _, total = ask("Sum Revenue", "cached")
                    assert total["numerical_results"] == {"Sum of Revenue": 4_000_000}
                    for i in range(count):
                        elapsed, result = ask("What is the total Revenue?", "cached")
                        assert result["evidence"]["cache_hit"]
                        timings["cached"].append(elapsed)
                    _, group = ask("Average Revenue by Region", "follow-up")
                    _, follow = ask("What about North?", "follow-up")
                    assert follow["evidence"]["operation"]["parent_turn"] == group["message_id"]
                    assert follow["numerical_results"] == {"Mean of Revenue": 20}
                    assert provider.call_count == 0 and indexing.call_count == 1
                    complex_trials = 3 if live_model else 5
                    for i in range(complex_trials):
                        started = perf_counter()
                        with client.stream("POST", "/api/chat/stream", json={
                            "dataset_id": dataset_id,
                            "message": "Why might a dashboard use Region as a segment when interpreting Revenue?",
                            "session_id": str(i),
                        }) as response:
                            response.raise_for_status()
                            first = True
                            for line in response.iter_lines():
                                if not line.startswith("data: "):
                                    continue
                                event = json.loads(line[6:])
                                elapsed = (perf_counter() - started) * 1000
                                if event["type"] == "delta" and first:
                                    timings["first_delta"].append(elapsed)
                                    first = False
                                if event["type"] == "complete":
                                    status = event["data"]["evidence"]["status"]
                                    if not live_model:
                                        assert status == "contextual"
                                    if status == "contextual":
                                        timings["complex_complete"].append(elapsed)
                    results = {key: summarize(values) for key, values in timings.items()}
                    results["follow_up_mean_north"] = follow["numerical_results"]["Mean of Revenue"]
                    results["complex_trials_completed"] = f"{len(timings['complex_complete'])}/{complex_trials}"
                    return results
            finally:
                server.should_exit = True
                runner.join(10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--live-model", action="store_true", help="Send the synthetic schema prompt to your configured model.")
    args = parser.parse_args()
    print(json.dumps(benchmark(max(2, args.count), live_model=args.live_model), indent=2))
