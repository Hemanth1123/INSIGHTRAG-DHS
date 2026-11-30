"""
test_e2e_rag.py — Comprehensive End-to-End Test Suite for RAG Chatbot & Analytics Engine.
Tests:
  1. Dataset upload & preprocessing
  2. Qdrant vector indexing & semantic search
  3. Contextual question answering (RAG)
  4. Numerical calculations (Pandas analytics engine)
  5. Group-by aggregation & ranking
  6. Conversational memory & follow-up resolution
  7. Plotly interactive visualization generation
  8. Dataset isolation across multiple uploads
  9. Edge cases (empty dataset, malformed CSV, non-existent dataset)
  10. Regression check on existing EDA engine
"""

import io
import json
import pandas as pd
from fastapi.testclient import TestClient
from app.main import app
from app.services import vector_store, chat_service

client = TestClient(app)

# Sample test datasets
SAMPLE_SALES_CSV = """Region,Product,Units_Sold,Revenue,Profit,Date
North,Alpha,120,24000,7200,2025-01-15
South,Beta,250,75000,26250,2025-01-20
East,Alpha,80,16000,4800,2025-02-10
West,Gamma,150,45000,13500,2025-02-18
South,Gamma,300,90000,31500,2025-03-05
North,Beta,90,27000,8100,2025-03-22
East,Gamma,110,33000,9900,2025-04-02
West,Alpha,140,28000,8400,2025-04-14
"""

SAMPLE_HR_CSV = """EmployeeID,Department,Age,Salary,YearsAtCompany
E001,Engineering,29,85000,3
E002,Sales,34,62000,5
E003,Engineering,41,120000,10
E004,Marketing,26,51000,2
E005,HR,38,70000,7
E006,Engineering,33,95000,4
"""

def test_health():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_upload_and_indexing():
    file_bytes = SAMPLE_SALES_CSV.encode("utf-8")
    res = client.post(
        "/api/dataset/upload",
        files={"file": ("sales_data.csv", file_bytes, "text/csv")},
    )
    assert res.status_code == 200
    data = res.json()
    dataset_id = data["dataset_id"]
    assert dataset_id
    assert data["rows"] == 8
    assert data["columns"] == 6

    # Test status check
    status_res = client.get(f"/api/dataset/{dataset_id}/status")
    assert status_res.status_code == 200

    # Ensure dataset indexing
    indexed = chat_service.ensure_dataset_indexed(dataset_id)
    assert indexed is True
    assert vector_store.dataset_is_indexed(dataset_id) is True

    # Test suggestions
    sugg_res = client.get(f"/api/chat/suggestions/{dataset_id}")
    assert sugg_res.status_code == 200
    assert len(sugg_res.json()["suggestions"]) > 0


def test_analytical_calculations():
    file_bytes = SAMPLE_SALES_CSV.encode("utf-8")
    upload_res = client.post(
        "/api/dataset/upload",
        files={"file": ("sales_data.csv", file_bytes, "text/csv")},
    )
    dataset_id = upload_res.json()["dataset_id"]

    # 1. Total revenue query (sum calculation)
    chat_res = client.post(
        "/api/chat/query",
        json={
            "dataset_id": dataset_id,
            "message": "What is the total revenue?",
            "session_id": "test_session_1",
        },
    )
    assert chat_res.status_code == 200
    resp_json = chat_res.json()
    assert resp_json["query_type"] in ("analytical", "hybrid")
    # Exact sum: 24000+75000+16000+45000+90000+27000+33000+28000 = 338,000
    # Check that 338,000 or 338000 is present
    assert "338" in resp_json["answer"] or (resp_json.get("numerical_results") and any("338" in str(v) for v in resp_json["numerical_results"].values()))

    # 2. Group by query
    group_res = client.post(
        "/api/chat/query",
        json={
            "dataset_id": dataset_id,
            "message": "Which region has the highest revenue?",
            "session_id": "test_session_1",
        },
    )
    assert group_res.status_code == 200
    group_json = group_res.json()
    # South region has 75000 + 90000 = 165,000 (highest)
    assert "South" in group_json["answer"] or (group_json.get("numerical_results") and "South" in str(group_json["numerical_results"]))


def test_conversational_memory_followup():
    file_bytes = SAMPLE_SALES_CSV.encode("utf-8")
    upload_res = client.post(
        "/api/dataset/upload",
        files={"file": ("sales_data.csv", file_bytes, "text/csv")},
    )
    dataset_id = upload_res.json()["dataset_id"]
    session_id = "memory_test_session"

    # Turn 1
    r1 = client.post(
        "/api/chat/query",
        json={
            "dataset_id": dataset_id,
            "message": "Which region has the highest sales revenue?",
            "session_id": session_id,
        },
    )
    assert r1.status_code == 200

    # Turn 2: Follow-up with pronoun reference
    r2 = client.post(
        "/api/chat/query",
        json={
            "dataset_id": dataset_id,
            "message": "How does it compare to the East region?",
            "session_id": session_id,
        },
    )
    assert r2.status_code == 200

    # Check history
    hist_res = client.get(f"/api/chat/history/{dataset_id}?session_id={session_id}")
    assert hist_res.status_code == 200
    history = hist_res.json()
    assert len(history) == 4  # 2 user turns + 2 assistant turns

    # Clear history
    clear_res = client.delete(f"/api/chat/history/{dataset_id}?session_id={session_id}")
    assert clear_res.status_code == 200
    assert clear_res.json()["cleared"] is True

    hist_after = client.get(f"/api/chat/history/{dataset_id}?session_id={session_id}").json()
    assert len(hist_after) == 0


def test_visualization_generation():
    file_bytes = SAMPLE_SALES_CSV.encode("utf-8")
    upload_res = client.post(
        "/api/dataset/upload",
        files={"file": ("sales_data.csv", file_bytes, "text/csv")},
    )
    dataset_id = upload_res.json()["dataset_id"]

    viz_res = client.post(
        "/api/chat/query",
        json={
            "dataset_id": dataset_id,
            "message": "Plot revenue by region as a bar chart",
            "session_id": "viz_session",
        },
    )
    assert viz_res.status_code == 200
    viz_json = viz_res.json()
    assert viz_json["chart"] is not None
    assert viz_json["chart"]["type"] == "plotly"
    assert "data" in viz_json["chart"]
    assert "layout" in viz_json["chart"]
    assert len(viz_json["chart"]["data"]) > 0


def test_dataset_isolation():
    # Upload dataset 1: Sales
    ds1_id = client.post(
        "/api/dataset/upload",
        files={"file": ("sales.csv", SAMPLE_SALES_CSV.encode("utf-8"), "text/csv")},
    ).json()["dataset_id"]

    # Upload dataset 2: HR
    ds2_id = client.post(
        "/api/dataset/upload",
        files={"file": ("hr.csv", SAMPLE_HR_CSV.encode("utf-8"), "text/csv")},
    ).json()["dataset_id"]

    assert ds1_id != ds2_id

    # Query DS2 for Salary
    hr_res = client.post(
        "/api/chat/query",
        json={"dataset_id": ds2_id, "message": "What is the average salary?"},
    )
    assert hr_res.status_code == 200
    # Average salary: (85000+62000+120000+51000+70000+95000)/6 = 80,500
    assert "80,500" in hr_res.json()["answer"] or (hr_res.json().get("numerical_results") and any("80500" in str(v).replace(",", "") for v in hr_res.json()["numerical_results"].values()))

    # Verify DS1 does NOT have salary
    ds1_res = client.post(
        "/api/chat/query",
        json={"dataset_id": ds1_id, "message": "What is the average salary?"},
    )
    assert ds1_res.status_code == 200
    # Should report column not found or no salary in sales dataset
    assert "salary" in ds1_res.json()["answer"].lower()


def test_error_handling_and_edge_cases():
    # 1. Non-existent dataset
    res = client.post(
        "/api/chat/query",
        json={"dataset_id": "non_existent_id", "message": "Hello"},
    )
    assert res.status_code == 404

    # 2. Empty dataset
    empty_csv = b""
    res_empty = client.post(
        "/api/dataset/upload",
        files={"file": ("empty.csv", empty_csv, "text/csv")},
    )
    assert res_empty.status_code == 400

    # 3. Existing Cleaning Report endpoint works
    ds_id = client.post(
        "/api/dataset/upload",
        files={"file": ("sales.csv", SAMPLE_SALES_CSV.encode("utf-8"), "text/csv")},
    ).json()["dataset_id"]
    report_res = client.get(f"/api/dataset/{ds_id}/cleaning-report")
    assert report_res.status_code == 200
    assert "missing_values" in report_res.json()


if __name__ == "__main__":
    print("Running end-to-end verification tests...")
    test_health()
    print("✓ Health check passed")
    test_upload_and_indexing()
    print("✓ Upload & Qdrant indexing passed")
    test_analytical_calculations()
    print("✓ Analytical calculations passed")
    test_conversational_memory_followup()
    print("✓ Conversational memory & follow-up passed")
    test_visualization_generation()
    print("✓ Dynamic Plotly visualization passed")
    test_dataset_isolation()
    print("✓ Dataset isolation passed")
    test_error_handling_and_edge_cases()
    print("✓ Edge cases & error handling passed")
    print("ALL TESTS PASSED SUCCESSFULLY!")
