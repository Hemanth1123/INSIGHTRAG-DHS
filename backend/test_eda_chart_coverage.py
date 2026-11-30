import numpy as np
import pandas as pd
from unittest.mock import Mock

from app.routers import eda
from app.services import eda_engine, insights


def test_short_or_missing_ai_plan_has_broad_chart_coverage(monkeypatch):
    rng = np.random.default_rng(42)
    frame = pd.DataFrame({f"Metric_{i}": rng.integers(0, 100, 120) for i in range(10)})
    frame["Region"] = ["North", "South", "West"] * 40

    def no_provider(*args):
        raise RuntimeError("Provider offline")

    for planner in (no_provider, lambda _: {"analyses": [{"columns": ["Metric_0"], "plot_type": "histplot"}]}):
        probe = Mock(side_effect=planner)
        monkeypatch.setattr(insights, "plan_eda_analyses", probe)
        monkeypatch.setattr(insights, "explain_custom_analyses_batch", lambda _: {"insights": []})
        events = eda_engine.run_full_eda_generator(frame, progressive=True)
        assert [next(events)["type"] for _ in range(3)] == ["progress", "overview", "distributions"]
        early = next(event for event in events if event["type"] == "results")["data"]
        probe.assert_not_called()
        result = list(events)[-1]["data"]
        probe.assert_called_once()
        numeric = result["numerical_columns"]
        assert {chart["name"] for chart in numeric} == set(frame.columns) - {"Region"}
        assert len(numeric) + len(result["categorical_columns"]) + len(result["custom_analyses"]) + 1 == 78
        assert len(early["custom_analyses"]) == len(result["custom_analyses"])
        assert any(chart["type"] == "multivariate" for chart in result["custom_analyses"])
        for chart in numeric:
            data = chart["chart"]["data"][0]
            if data["type"] == "bar":
                assert sum(data["y"]) == len(frame)


def test_legacy_dashboard_cache_is_refreshed(monkeypatch):
    frame = pd.DataFrame({"Revenue": [1, 2, 3]})
    monkeypatch.setattr(eda.dataset_store, "load_dataframe", lambda _: frame)
    monkeypatch.setattr(eda.dataset_store, "dataset_exists", lambda _: True)
    monkeypatch.setattr(eda.dataset_store, "load_eda_cache", lambda _: {"numerical_columns": []})
    cached, loaded = eda._load_eda("sample", True)
    assert cached is None and loaded is frame
    monkeypatch.setattr(eda.dataset_store, "load_eda_cache", lambda _: {"coverage_version": eda._EDA_CACHE_VERSION})
    cached, loaded = eda._load_eda("sample", True)
    assert '"type":"complete"' in cached and loaded is None
