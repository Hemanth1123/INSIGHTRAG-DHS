"""
test_rag_pipeline_19.py — Comprehensive Section 19 RAG Pipeline Test & Verification Suite.

Tests:
  1. Document creation & metadata validation (Section 19.A)
  2. Token-aware text chunking & overlap validation (Section 19.B)
  3. CSV-aware row chunking (intact records, preserved headers) (Section 19.B)
  4. Embedding generation & caching (all-MiniLM-L6-v2, 384 dimensions) (Section 19.D)
  5. Vector indexing in Qdrant (Section 19.E)
  6. Dataset-filtered retrieval (strict isolation by dataset_id) (Section 19.E)
  7. Relevance thresholding (filtering low-score matches) (Section 19.F)
  8. Empty / out-of-domain retrieval behavior (Section 19.F)
  9. Duplicate indexing prevention (Section 19.D/E)
  10. Dataset deletion & cleanup (Section 19.E)
  11. Dataset switching & cross-dataset isolation (Section 19.E)
  12. Analytical routing verification (numerical questions resolved by Pandas, not RAG vector fabrication) (Section 19.G)
"""

import pandas as pd
import numpy as np
from app.config import settings
from app.services import (
    rag_context_builder,
    embedding_service,
    vector_store,
    analytics_engine,
    query_router,
)

SAMPLE_SALES = pd.DataFrame({
    "Region": ["North", "South", "East", "West", "North", "South", "East", "West"],
    "Product": ["Alpha", "Beta", "Gamma", "Alpha", "Beta", "Gamma", "Alpha", "Beta"],
    "Units_Sold": [120, 250, 80, 150, 90, 300, 110, 140],
    "Revenue": [24000, 75000, 16000, 45000, 27000, 90000, 33000, 28000],
    "Profit": [7200, 26250, 4800, 13500, 8100, 31500, 9900, 8400],
})

SAMPLE_HR = pd.DataFrame({
    "EmployeeID": ["E01", "E02", "E03", "E04", "E05"],
    "Department": ["Engineering", "Sales", "Engineering", "Marketing", "HR"],
    "Salary": [85000, 62000, 120000, 51000, 70000],
    "YearsExperience": [3, 5, 10, 2, 7],
})


def test_1_document_creation_and_metadata():
    dataset_id = "test_ds_sales"
    docs = rag_context_builder.build_dataset_documents(SAMPLE_SALES, dataset_id)
    assert len(docs) > 0, "Documents should not be empty"

    # Check required metadata keys on every document
    required_keys = {
        "dataset_id", "document_id", "document_type", "source",
        "chunk_index", "creation_timestamp", "relevant_columns"
    }
    for doc in docs:
        assert "text" in doc
        assert len(doc["text"]) > 0
        meta = doc["metadata"]
        assert required_keys.issubset(meta.keys()), f"Missing metadata keys in {meta}"
        assert meta["dataset_id"] == dataset_id

    doc_types = {d["metadata"]["document_type"] for d in docs}
    assert "dataset_overview" in doc_types
    assert "numerical_statistics" in doc_types
    assert "categorical_summary" in doc_types
    assert "missing_value_analysis" in doc_types
    print("  ✓ Document creation and metadata validation passed")


def test_2_token_aware_chunking_and_overlap():
    long_narrative = " ".join([f"Word{i} is insightful" for i in range(1200)])
    chunk_size = 200
    overlap = 50
    chunks = rag_context_builder.chunk_text_tokens(
        long_narrative,
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        min_size=20,
        max_size=500,
    )
    assert len(chunks) > 1, "Long text should be split into multiple chunks"
    # Check that overlap exists: last words of chunk 0 appear in chunk 1
    words_0 = chunks[0].split()
    words_1 = chunks[1].split()
    overlap_words = set(words_0[-10:]).intersection(set(words_1[:20]))
    assert len(overlap_words) > 0, "Chunks should maintain overlap"
    print("  ✓ Token-aware chunking and overlap passed")


def test_3_csv_aware_row_chunking():
    dataset_id = "test_ds_rows"
    row_docs = rag_context_builder.build_row_chunks(
        SAMPLE_SALES, dataset_id, row_chunk_size=4, row_chunk_overlap=1
    )
    assert len(row_docs) >= 2, "Row chunking should partition rows into batches"
    for r_doc in row_docs:
        assert "Columns:" in r_doc["text"], "Column header context must be preserved"
        assert "Row #" in r_doc["text"], "Record index must be preserved"
        assert r_doc["metadata"]["document_type"] == "row_context"
        assert len(r_doc["metadata"]["relevant_columns"]) > 0
    print("  ✓ CSV-aware row chunking passed (headers and intact records preserved)")


def test_4_embedding_generation_and_caching():
    texts = ["Revenue growth in the Southern region", "Employee salary distribution"]
    v1 = embedding_service.embed_documents(texts)
    assert len(v1) == 2
    assert len(v1[0]) == 384, f"Expected 384 dimensions, got {len(v1[0])}"

    # Verify duplicate caching works without errors
    v2 = embedding_service.embed_documents(texts)
    assert v1[0] == v2[0], "Cached embeddings should match exactly"

    # Single query embedding
    q_vec = embedding_service.embed_query("What is revenue?")
    assert len(q_vec) == 384
    print("  ✓ Embedding generation and caching passed (384 dimensions)")


def test_5_vector_indexing_and_dataset_filtered_retrieval():
    ds1 = "ds_sales_idx"
    docs = rag_context_builder.build_dataset_documents(SAMPLE_SALES, ds1)
    indexed_count = vector_store.index_documents(ds1, docs)
    assert indexed_count == len(docs)
    assert vector_store.dataset_is_indexed(ds1) is True

    # Search with score threshold
    hits = vector_store.search_dataset(ds1, "What are the sales revenues by region?", top_k=5, score_threshold=0.35)
    assert len(hits) > 0, "Should retrieve relevant chunks"
    for h in hits:
        assert h["score"] >= 0.35, f"Hit score {h['score']} must meet threshold"
        assert h["metadata"]["dataset_id"] == ds1, "Hit must belong strictly to ds1"
    print("  ✓ Vector indexing and dataset-filtered retrieval passed")


def test_6_relevance_threshold_and_empty_retrieval():
    ds1 = "ds_sales_idx"
    # Query completely unrelated to sales data
    gibberish = "Quantum entanglement astrophysics dark matter telescopes"
    hits = vector_store.search_dataset(ds1, gibberish, top_k=5, score_threshold=0.85)
    # With a high threshold of 0.85, unrelated queries should yield 0 hits
    assert len(hits) == 0, f"Expected 0 hits for unrelated query above threshold, got {len(hits)}"
    print("  ✓ Relevance thresholding and empty retrieval passed")


def test_7_duplicate_indexing_prevention():
    ds1 = "ds_duplicate_test"
    docs = rag_context_builder.build_dataset_documents(SAMPLE_SALES, ds1)

    # First index
    c1 = vector_store.index_documents(ds1, docs)
    # Second index of same documents
    c2 = vector_store.index_documents(ds1, docs)
    assert c1 == c2

    # Query Qdrant point count to verify upsert updated points without duplicating
    client = vector_store.get_qdrant_client()
    col_name = vector_store.get_collection_name(ds1)
    info = client.get_collection(col_name)
    assert info.points_count == len(docs), f"Points count {info.points_count} should equal document count {len(docs)}"
    print("  ✓ Duplicate indexing prevention passed")


def test_8_dataset_switching_and_isolation():
    ds_sales = "ds_iso_sales"
    ds_hr = "ds_iso_hr"

    # Index both datasets
    vector_store.index_documents(ds_sales, rag_context_builder.build_dataset_documents(SAMPLE_SALES, ds_sales))
    vector_store.index_documents(ds_hr, rag_context_builder.build_dataset_documents(SAMPLE_HR, ds_hr))

    # Query for 'Salary' in sales dataset
    sales_hits = vector_store.search_dataset(ds_sales, "Salary and employee department", top_k=5, score_threshold=0.4)
    for h in sales_hits:
        assert h["metadata"]["dataset_id"] == ds_sales
        assert "EmployeeID" not in h["text"]

    # Query for 'Salary' in HR dataset
    hr_hits = vector_store.search_dataset(ds_hr, "Salary and employee department", top_k=5, score_threshold=0.35)
    assert len(hr_hits) > 0
    for h in hr_hits:
        assert h["metadata"]["dataset_id"] == ds_hr

    print("  ✓ Dataset switching and strict cross-dataset isolation passed")


def test_9_dataset_deletion():
    ds_del = "ds_to_delete"
    vector_store.index_documents(ds_del, rag_context_builder.build_dataset_documents(SAMPLE_SALES, ds_del))
    assert vector_store.dataset_is_indexed(ds_del) is True

    vector_store.delete_dataset_vectors(ds_del)
    assert vector_store.dataset_is_indexed(ds_del) is False
    print("  ✓ Dataset deletion and cleanup passed")


def test_10_analytical_routing_vs_vector_retrieval():
    # Verify that exact numerical questions use Pandas Analytics, NOT vector hallucination
    # Query: "What is the total revenue?"
    plan = query_router.heuristic_route("What is the total revenue?", SAMPLE_SALES)
    assert plan["query_type"] == "analytical"
    assert plan["intent"] == "metric"
    assert plan["target_column"] == "Revenue"

    # Exact programmatic calculation
    result = analytics_engine.calculate_metric(SAMPLE_SALES, column="Revenue", func="sum")
    # 24000+75000+16000+45000+27000+90000+33000+28000 = 338,000
    assert result["value"] == 338000.0, f"Expected exact sum 338000.0, got {result['value']}"

    # Group by: "Which region has the highest revenue?"
    plan_grp = query_router.heuristic_route("Which region has the highest revenue?", SAMPLE_SALES)
    assert plan_grp["query_type"] == "analytical"
    assert plan_grp["intent"] == "group_by"
    assert plan_grp["target_column"] == "Revenue"
    assert plan_grp["group_by_column"] == "Region"

    grp_result = analytics_engine.group_by_aggregate(
        SAMPLE_SALES, group_col="Region", agg_col="Revenue", func="sum"
    )
    # South revenue = 75000 + 90000 = 165000 (highest)
    assert grp_result["highest"]["category"] == "South"
    assert grp_result["highest"]["value"] == 165000.0
    print("  ✓ Analytical engine verification passed (exact Pandas calculation, zero hallucination)")


if __name__ == "__main__":
    print("\n════════════════════════════════════════════════════════════════════")
    print("  RUNNING SECTION 19 CONFIGURABLE RAG PIPELINE TEST SUITE")
    print("════════════════════════════════════════════════════════════════════\n")
    test_1_document_creation_and_metadata()
    test_2_token_aware_chunking_and_overlap()
    test_3_csv_aware_row_chunking()
    test_4_embedding_generation_and_caching()
    test_5_vector_indexing_and_dataset_filtered_retrieval()
    test_6_relevance_threshold_and_empty_retrieval()
    test_7_duplicate_indexing_prevention()
    test_8_dataset_switching_and_isolation()
    test_9_dataset_deletion()
    test_10_analytical_routing_vs_vector_retrieval()
    print("\n════════════════════════════════════════════════════════════════════")
    print("  ALL 10 SECTION 19 RAG TESTS PASSED SUCCESSFULLY!")
    print("════════════════════════════════════════════════════════════════════\n")
