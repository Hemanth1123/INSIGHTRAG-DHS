import csv
from io import BytesIO, StringIO
import math

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.models.studio import StudioChartQuery, StudioQuery
from app.services import studio_charts, studio_data
from test_chat_workspace import upload, workspace

DATA = (
    b"Row_ID,Region,Amount,Cost,Date\n1,North,10,3,2025-01-01\n2,South,20,6,2025-01-02\n"
    b"3,North,30,8,2025-01-03\n4,West,40,9,2025-01-04\n5,North,50,12,2025-01-05\n"
)


def basic(dataset_id, **updates):
    return {
        "source": {"dataset_id": dataset_id}, "chart": "bar",
        "fields": {"x": "Region", "y": [{"column": "Amount", "aggregate": "sum"}]},
        **updates,
    }


def rule(column, op, value="", **extras):
    return {"column": column, "op": op, "value": value, **extras}


def test_filtered_rows_chart_and_exports_use_same_selection(workspace):
    dataset_id = upload(workspace, data=DATA)
    query = basic(dataset_id, filters=[
        rule("Region", "eq", "North"), rule("Amount", "gt", "30", logic="or"),
        rule("Date", "between", "2025-01-01", end="2025-01-04"),
    ], selection={"mode": "all", "excluded": [1]})
    rows = workspace.post("/api/studio/rows?limit=2&offset=1", json=query).json()
    assert rows["total"] == 5 and rows["eligible"] == 3 and rows["selected"] == 2
    assert [item["id"] for item in rows["rows"]] == [3, 4]
    chart = workspace.post("/api/studio/render", json=query)
    assert chart.status_code == 200, chart.text
    assert chart.json()["rows"] == [{"Region": "North", "sum(Amount)": 30}, {"Region": "West", "sum(Amount)": 40}]
    assert workspace.post("/api/studio/render", json=query).json()["cached"]
    response = workspace.post("/api/studio/export/csv", json=query)
    data = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
    assert data == [["Region", "sum(Amount)"], ["North", "30"], ["West", "40"]]
    response = workspace.post("/api/studio/export/xlsx", json=query)
    sheet = load_workbook(BytesIO(response.content), read_only=True).active
    assert list(sheet.values) == [("Region", "sum(Amount)"), ("North", 30), ("West", 40)]
    assert TestClient(app).post("/api/studio/render", json=query).status_code == 404


def test_row_modes_search_and_independent_filter_groups(workspace):
    dataset_id = upload(workspace, data=DATA)
    source = {"dataset_id": dataset_id}
    for mode, args, expected in [
        ("checked", {"checked": [2, 3, 5], "excluded": [3]}, {2, 5}),
        ("range", {"first": 2, "last": 4}, {2, 3, 4}),
        ("top", {"n": 2, "order_by": "Amount"}, {4, 5}),
        ("bottom", {"n": 2, "order_by": "Amount"}, {1, 2}),
    ]:
        result = workspace.post("/api/studio/rows", json={"source": source, "selection": {"mode": mode, **args}}).json()
        assert {row["id"] for row in result["rows"] if row["selected"]} == expected
    sampled = {"source": source, "selection": {"n": 3, "seed": 5, "mode": "sample"}}
    first = workspace.post("/api/studio/rows", json=sampled).json()
    assert first["selected"] == 3 and first == workspace.post("/api/studio/rows", json=sampled).json()
    searched = workspace.post("/api/studio/rows", json={"source": source, "search": "north"}).json()
    assert searched["selected"] == 3
    grouped = workspace.post("/api/studio/rows", json={
        "source": source, "filters": [rule("Region", "eq", "North")],
        "dashboard_filters": [rule("Amount", "eq", "10"), rule("Region", "eq", "West", logic="or")],
    }).json()
    assert [row["id"] for row in grouped["rows"]] == [1]


def test_joins_prevent_expansion_and_preserve_sources(workspace):
    left = upload(workspace, data=b"Key,Amount\n1,10\n2,20\n")
    right = upload(workspace, filename="lookup.csv", data=b"Key,Team\n1,One\n1,Two\n2,Three\n", staged=True)
    source = {"dataset_id": left, "joins": [{"right_id": right, "left_key": "Key", "right_key": "Key", "how": "left"}]}
    assert workspace.post("/api/studio/source", json=source).status_code == 400
    result = workspace.post("/api/studio/source", json={**source, "allow_expansion": True})
    assert result.status_code == 200, result.text
    assert result.json()["rows"] == 3
    assert {item["name"] for item in result.json()["columns"]} == {"Key", "Amount", "Team"}
    assert workspace.post("/api/studio/source", json={"dataset_id": left}).json()["rows"] == 2
    outsider = TestClient(app)
    assert outsider.post("/api/studio/source", json=source).status_code == 404


@pytest.mark.parametrize(("operation", "expected"), [
    ("sum", 90), ("mean", 30), ("count", 3), ("nunique", 3), ("min", 10), ("max", 50), ("median", 30),
    ("std", 20), ("var", 400), ("percentile", 40), ("percent_total", 60), ("running_total", 90), ("cumulative_average", 30),
])
def test_independent_aggregations(operation, expected):
    frame = pd.DataFrame({"Group": ["A", "A", "A", "B"], "Amount": [10, 30, 50, 60], "Cost": [1, 2, 3, 4]})
    query = StudioChartQuery.model_validate(basic("abcdef012345", fields={
        "x": "Group", "y": [{"column": "Amount", "aggregate": operation, "percentile": 75}],
        "secondary": [{"column": "Cost", "aggregate": "sum"}],
    }))
    output, data = studio_charts.studio_result(frame, query, studio_data.field_profiles(frame))
    assert math.isclose(float(data.iloc[0, 1]), expected)
    assert data.iloc[0, 2] == 6
    assert output["chart"]["data"][-1]["yaxis"] == "y2"


def spec_for(kind, detail):
    req = detail["requires"]
    fields = {}
    roles = {
        "x": "X" if req.get("x") == "numeric" else "Date" if req.get("x") == "datetime" else "Category",
        "z": "Z", "frame": "Category", "latitude": "Latitude", "longitude": "Longitude", "location": "Country",
        "target": "End" if req.get("target") == "datetime" else "Predicted",
        "open": "Open", "high": "High", "low": "Low", "close": "Close", "size": "Y",
    }
    for key in req:
        if key != "y":
            fields[key] = roles[key]
    if "y" in req:
        measure = "Score" if kind in {"roc", "precision_recall"} else "Y"
        agg = "sum" if kind in studio_charts._CART | {"gauge", "bullet", "choropleth", "sankey"} else "none"
        fields["y"] = [{"column": measure, "aggregate": agg}]
        if req["y"] == "numeric_many":
            fields["y"].append({"column": "Z"})
    if kind == "range_bar":
        fields["z"] = "High range"
    if kind in {"roc", "precision_recall"}:
        fields["x"] = "Label"
    if kind in {"shap", "cluster"}:
        fields["legend"] = "Category"
    if kind == "geo_flow":
        fields.update({"x": "Latitude", "z": "Longitude"})
    return StudioChartQuery.model_validate(basic("abcdef012345", chart=kind, fields=fields, period=4, positive="Yes", benchmark=25))


@pytest.fixture(scope="module")
def chart_frame():
    count = 32
    values = np.arange(count)
    dates = pd.date_range("2025-01-01", periods=count)
    return pd.DataFrame({
        "X": values + 1, "Y": values + 10, "Z": values * 1.3 + 2, "Category": np.resize(["A", "B", "C", "D"], count),
        "Date": dates, "End": dates + pd.Timedelta(days=1), "Open": values + 3, "High": values + 5,
        "Low": values + 1, "Close": values + 4, "Latitude": np.linspace(-50, 50, count),
        "Longitude": np.linspace(-100, 100, count), "Country": np.resize(["USA", "IND", "GBR", "CAN"], count),
        "Label": np.resize(["Yes", "No"], count), "Predicted": np.resize(["No", "No", "Yes"], count),
        "Score": np.linspace(.05, .95, count), "High range": values + 20,
    })


@pytest.mark.parametrize("kind", list(studio_charts.CATALOG))
def test_every_catalog_variant_builds_actual_traces(kind, chart_frame):
    result, data = studio_charts.studio_result(chart_frame, spec_for(kind, studio_charts.CATALOG[kind]), studio_data.field_profiles(chart_frame))
    assert result["chart"]["data"] and len(data)
    assert result["evidence"]["selected_rows"] == len(chart_frame)
    assert result["evidence"]["plan"]["chart"] == kind


def test_facets_render_on_separate_axes(chart_frame):
    query = StudioChartQuery.model_validate(basic("abcdef012345", fields={"x": "Label", "facet_col": "Category", "y": [{"column": "Y", "aggregate": "mean"}]}))
    result, _ = studio_charts.studio_result(chart_frame, query, studio_data.field_profiles(chart_frame))
    assert result["chart"]["layout"]["grid"]["columns"] == 4
    assert {trace["xaxis"] for trace in result["chart"]["data"]} == {"x", "x2", "x3", "x4"}


def test_dashboard_persists_across_clients_but_is_owner_scoped(workspace):
    dataset_id = upload(workspace, data=DATA)
    config = {"id": "dash-1234", "name": "Regional performance", "charts": [
        {"id": "tile-1234", "query": basic(dataset_id), "style": {"title": "Revenue"}, "width": 8, "height": 420},
    ], "filters": [rule("Region", "eq", "North")]}
    result = workspace.put("/api/studio/dashboards/dash-1234", json=config)
    assert result.status_code == 200, result.text
    same = TestClient(app, cookies=workspace.cookies)
    assert same.get("/api/studio/dashboards").json()[0]["charts"][0]["width"] == 8
    assert TestClient(app).get("/api/studio/dashboards").json() == []
    assert same.delete("/api/studio/dashboards/dash-1234").json() == []


def test_large_selection_keeps_exact_aggregate_and_bounded_preview(workspace):
    file = "Row_ID,Region,Amount\n" + "\n".join(f"{i},{'West' if i % 2 else 'East'},{i}" for i in range(100_000))
    dataset_id = upload(workspace, data=file.encode())
    query = basic(dataset_id, filters=[rule("Amount", "ge", "50000")])
    rows = workspace.post("/api/studio/rows", params={"offset": 10_000, "limit": 100}, json=query).json()
    assert rows["selected"] == 50_000 and len(rows["rows"]) == 100
    assert rows["rows"][0]["values"]["Amount"] == 60000
    result = workspace.post("/api/studio/render", json=query).json()
    assert sum(item["sum(Amount)"] for item in result["rows"]) == sum(range(50_000, 100_000))



def test_eight_joins_and_sixty_four_dashboard_tiles(workspace):
    base = upload(workspace, data=b"Key,Amount\n1,10\n2,20\n", staged=True)
    joins = []
    for index in range(8):
        right = upload(workspace, data=f"Key,Dim_{index}\n1,One\n2,Two\n".encode(), staged=True)
        joins.append({"right_id": right, "left_key": "Key", "right_key": "Key", "how": "left"})
    source = {"dataset_id": base, "joins": joins}
    profile = workspace.post("/api/studio/source", json=source)
    assert profile.status_code == 200, profile.text
    assert profile.json()["rows"] == 2
    assert len(profile.json()["sources"]) == 9
    assert profile.json()["column_count"] == 10
    query = basic(base, source=source, fields={"x": "Dim_7", "y": [{"column": "Amount", "aggregate": "sum"}]})
    spec = {"id": "dash-sixty-four", "name": "Full dashboard", "charts": [
        {"id": f"tile-{index}", "query": query} for index in range(64)
    ]}
    saved = workspace.put("/api/studio/dashboards/dash-sixty-four", json=spec)
    assert saved.status_code == 200, saved.text
    assert len(workspace.get("/api/studio/dashboards").json()[0]["charts"]) == 64
    result = workspace.post("/api/studio/render", json=query).json()
    assert result["rows"] == [{"Dim_7": "One", "sum(Amount)": 10}, {"Dim_7": "Two", "sum(Amount)": 20}]


def test_cross_filters_keep_different_case_categories_separate(workspace):
    dataset_id = upload(workspace, data=b"Region,Amount\nNORTH,10\nnorth,20\nNorth,30\n")
    query = basic(dataset_id, orientation="horizontal", cross_filters=[rule("Region", "exact", "North")])
    response = workspace.post("/api/studio/render", json=query)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["rows"] == [{"Region": "North", "sum(Amount)": 30}]
    assert result["evidence"]["cross_axis"] == "y"
    assert result["chart"]["data"][0]["orientation"] == "h"
