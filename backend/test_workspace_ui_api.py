from fastapi.testclient import TestClient

from app.main import app
from test_chat_workspace import ask, upload, workspace


DATA = b"Order_ID,Region,Revenue,Date\n1,North,10,2025-01-01\n2,South,15,2025-01-02\n3,North,20,2025-02-01\n4,South,8,2025-02-02\n"


def test_preview_search_sort_and_profile(workspace):
    dataset_id = upload(workspace, data=DATA)
    base = f"/api/dataset/{dataset_id}"
    preview = workspace.get(base + "/preview", params={
        "search": "north", "sort": "Revenue", "descending": True, "limit": 1,
    }).json()
    assert preview["total"] == 2
    assert preview["rows"][0]["Revenue"] == 20
    miss = workspace.get(base + "/preview", params={"search": "[N.*]"}).json()
    assert miss["total"] == 0
    profile = workspace.get(base + "/column-profile", params={"column": "Revenue"}).json()
    assert profile == {"Nonblank": 4, "Missing": 0, "Distinct": 4, "Minimum": 8, "Maximum": 20, "Mean": 13.25}
    assert workspace.get(base + "/preview", params={"sort": "absent"}).status_code == 400
    assert TestClient(app).get(base + "/preview").status_code == 404


def test_dashboard_charts_use_actual_filtered_values(workspace):
    dataset_id = upload(workspace, data=DATA)
    url = f"/api/dataset/{dataset_id}/chart"
    for kind in ("bar", "line", "area", "donut"):
        response = workspace.get(url, params={
            "kind": kind, "dimension": "Region", "measure": "Revenue", "date_column": "Date",
            "start": "2025-01-01", "end": "2025-01-31",
        })
        assert response.status_code == 200, response.text
        data = response.json()
        trace = data["chart"]["data"][0]
        assert data["rows"] == 2
        assert dict(zip(trace.get("labels", trace.get("x")), trace.get("values", trace.get("y")))) == {
            "North": 10, "South": 15
        }
        if kind == "area":
            assert trace["fill"] == "tozeroy"
    result = workspace.get(url, params={"kind": "scatter", "dimension": "Order_ID", "measure": "Revenue",
                                         "filter_column": "Region", "filter_value": "South"}).json()
    assert result["rows"] == 2
    assert result["chart"]["data"][0]["y"] == [15, 8]


def test_branch_is_isolated_and_preserves_working_state(workspace):
    dataset_id = upload(workspace, data=DATA)
    first = ask(workspace, dataset_id, "Average Revenue by Region", "main")
    ask(workspace, dataset_id, "What about South?", "main")
    created = workspace.post("/api/chat/branch", json={
        "dataset_id": dataset_id, "session_id": "main", "message_id": first["message_id"],
    })
    assert created.status_code == 200, created.text
    branch = created.json()["session_id"]
    follow = ask(workspace, dataset_id, "What about North?", branch)
    assert follow["numerical_results"] == {"Mean of Revenue": 15.0}
    assert follow["evidence"]["operation"]["parent_turn"] == first["message_id"]
    history = workspace.get(f"/api/chat/history/{dataset_id}", params={"session_id": "main"}).json()
    assert history[-2]["content"] == "What about South?"
    assert TestClient(app).post("/api/chat/branch", json={
        "dataset_id": dataset_id, "session_id": "main", "message_id": first["message_id"],
    }).status_code == 404
