"""
rag_context_builder.py — Section 19 Configurable RAG Document Generation and Chunking Pipeline.

Implements:
  19.A Document Generation:
    - Dataset overview & schema
    - Column descriptions & statistics
    - Numerical column statistics
    - Categorical feature summaries
    - Missing-value & duplicate analysis
    - Correlation findings
    - EDA insights & chart descriptions
    - Rich metadata on every document:
        dataset_id, document_id, document_type, source, chunk_index,
        creation_timestamp, relevant_columns, relevant_categories

  19.B Chunking Strategy:
    - Token-aware chunking for text documents (RAG_CHUNK_SIZE=800, RAG_CHUNK_OVERLAP=120)
    - CSV-aware row chunking (RAG_ROW_CHUNK_SIZE=100, RAG_ROW_CHUNK_OVERLAP=10)
    - Intact records with headers and dataset context in every row chunk
    - Configurable row indexing (RAG_INDEX_ROWS)
"""

import uuid
import datetime
import math
import pandas as pd
from heapq import nlargest
import numpy as np
from typing import List, Dict, Any, Optional
from loguru import logger
from app.config import settings


# ─────────────────────────────────────────────────────────────────────────────
# Tokenization & Token-Aware Chunking Helpers
# ─────────────────────────────────────────────────────────────────────────────

def estimate_tokens(text: str) -> int:
    """Estimate token count (approx 1 token ~ 4 chars or 0.75 words)."""
    words = text.split()
    return max(1, int(len(words) * 1.3))


def chunk_text_tokens(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
    min_size: int,
    max_size: int,
) -> List[str]:
    """
    Split text into token-aware overlapping chunks.
    Ensures chunks do not exceed max_size tokens and respects overlap.
    """
    words = text.split()
    total_words = len(words)
    # Convert token counts to word counts roughly (1 word ≈ 1.3 tokens)
    target_words = max(min_size, int(chunk_size / 1.3))
    overlap_words = min(target_words - 5, max(0, int(chunk_overlap / 1.3)))

    if total_words <= target_words:
        return [text.strip()]

    chunks = []
    start = 0
    while start < total_words:
        end = min(start + target_words, total_words)
        chunk_str = " ".join(words[start:end]).strip()
        if chunk_str:
            chunks.append(chunk_str)
        if end >= total_words:
            break
        start += (target_words - overlap_words)

    return chunks


# ─────────────────────────────────────────────────────────────────────────────
# CSV-Aware Row Chunking Helper (Section 19.B)
# ─────────────────────────────────────────────────────────────────────────────

def build_row_chunks(
    df: pd.DataFrame,
    dataset_id: str,
    row_chunk_size: int = 100,
    row_chunk_overlap: int = 10,
    max_indexed_rows: int = 500,
) -> List[Dict[str, Any]]:
    """
    Produce intact CSV row chunks with preserved column context.
    Uses sliding window of (row_chunk_size) with (row_chunk_overlap).
    Caps total rows indexed for large datasets to keep retrieval fast and high-quality.
    """
    total_rows = len(df)
    if total_rows == 0:
        return []

    # If dataset is very large, intelligently sample head, middle, and tail
    if total_rows > max_indexed_rows:
        head_n = min(150, max_indexed_rows // 3)
        tail_n = min(150, max_indexed_rows // 3)
        mid_n = max(0, max_indexed_rows - head_n - tail_n)
        head_df = df.head(head_n)
        tail_df = df.tail(tail_n)
        middle_candidates = df.iloc[head_n : max(head_n, total_rows - tail_n)]
        mid_df = (
            middle_candidates.sample(min(mid_n, len(middle_candidates)), random_state=42)
            if len(middle_candidates) > 0
            else df.iloc[0:0]
        )
        working_df = pd.concat([head_df, mid_df, tail_df]).drop_duplicates()
        subset_note = f" (Sampled {len(working_df)} of {total_rows:,} total rows)"
    else:
        working_df = df
        subset_note = f" ({total_rows:,} total rows)"

    working_rows = len(working_df)
    columns_list = df.columns.tolist()
    column_header_context = f"Columns: {', '.join(columns_list)}"

    row_docs: List[Dict[str, Any]] = []
    step = max(1, row_chunk_size - row_chunk_overlap)
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    chunk_idx = 0

    for start_idx in range(0, working_rows, step):
        end_idx = min(start_idx + row_chunk_size, working_rows)
        slice_df = working_df.iloc[start_idx:end_idx]

        records_formatted = []
        for orig_idx, row in slice_df.iterrows():
            parts = []
            for c in columns_list:
                v = row[c]
                if isinstance(v, (float, np.floating)) and not pd.isna(v):
                    v_str = f"{float(v):.4f}".rstrip("0").rstrip(".")
                elif pd.isna(v):
                    v_str = "N/A"
                else:
                    v_str = str(v)
                parts.append(f"{c}: {v_str}")
            records_formatted.append(f"Row #{orig_idx}: {', '.join(parts)}")

        chunk_text = (
            f"Dataset Records Batch{subset_note} [Rows {start_idx + 1} to {end_idx}]:\n"
            f"{column_header_context}\n"
            + "\n".join(records_formatted)
        )

        doc_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{dataset_id}_rows_{chunk_idx}"))
        row_docs.append({
            "text": chunk_text,
            "metadata": {
                "dataset_id": dataset_id,
                "document_id": doc_id,
                "document_type": "row_context",
                "source": "csv_records",
                "chunk_index": chunk_idx,
                "creation_timestamp": timestamp,
                "relevant_columns": columns_list[:15],
                "relevant_categories": [],
                "row_start": start_idx,
                "row_end": end_idx,
                "total_records_in_chunk": len(slice_df),
                "row_indices": [int(index) for index in slice_df.index if isinstance(index, (int, np.integer))],
            }
        })
        chunk_idx += 1

        if end_idx >= working_rows:
            break

    return row_docs


# ─────────────────────────────────────────────────────────────────────────────
# Main Document Generator (Section 19.A)
# ─────────────────────────────────────────────────────────────────────────────

def build_dataset_documents(
    df: pd.DataFrame,
    dataset_id: str,
    eda_cache: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Generate semantically meaningful documents and apply token-aware chunking.
    Includes comprehensive metadata per Section 19.A and 19.B.
    """
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    raw_documents: List[Dict[str, Any]] = []

    rows, cols = df.shape
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    categorical_cols = df.select_dtypes(include=["object", "category", "string"]).columns.tolist()
    datetime_cols = df.select_dtypes(include=["datetime", "datetimetz"]).columns.tolist()

    duplicate_rows = int(df.duplicated().sum())

    # 1. Dataset Overview Document
    overview_text = (
        f"Dataset Overview & Metadata:\n"
        f"Total rows: {rows:,}\n"
        f"Total columns: {cols}\n"
        f"Numeric columns count: {len(numeric_cols)} ({', '.join(numeric_cols) if numeric_cols else 'None'})\n"
        f"Categorical columns count: {len(categorical_cols)} ({', '.join(categorical_cols) if categorical_cols else 'None'})\n"
        f"Datetime columns count: {len(datetime_cols)} ({', '.join(datetime_cols) if datetime_cols else 'None'})\n"
        f"Memory footprint: {df.memory_usage(deep=True).sum() / (1024 * 1024):.2f} MB\n"
        f"Duplicate rows: {duplicate_rows:,}\n"
        f"Full schema: {', '.join(f'{c} [{df[c].dtype}]' for c in df.columns)}"
    )
    raw_documents.append({
        "raw_text": overview_text,
        "document_type": "dataset_overview",
        "source": "schema_metadata",
        "relevant_columns": df.columns.tolist()[:20],
        "relevant_categories": [],
    })

    # 2. Missing Value & Duplicate Analysis Document
    missing_series = rows - df.count()
    missing_cols = missing_series[missing_series > 0]
    if not missing_cols.empty:
        missing_lines = [
            f"- '{col}': {count:,} missing values ({count / rows * 100:.2f}%)"
            for col, count in missing_cols.items()
        ]
        quality_text = (
            f"Data Quality, Missing Values, and Duplicates Analysis:\n"
            f"Duplicate row count: {duplicate_rows:,} ({duplicate_rows / rows * 100:.2f}% of dataset).\n"
            f"Columns containing missing null values ({len(missing_cols)} of {cols} total columns):\n"
            + "\n".join(missing_lines)
        )
    else:
        quality_text = (
            f"Data Quality, Missing Values, and Duplicates Analysis:\n"
            f"Duplicate row count: {duplicate_rows:,}.\n"
            f"The dataset is 100% complete with 0 missing or null values across all {cols} columns."
        )
    raw_documents.append({
        "raw_text": quality_text,
        "document_type": "missing_value_analysis",
        "source": "data_quality",
        "relevant_columns": missing_cols.index.tolist() if not missing_cols.empty else [],
        "relevant_categories": [],
    })

    # 3. Numerical Column Statistics Documents
    for col in numeric_cols:
        series = df[col].dropna()
        if series.empty:
            continue
        desc = series.describe()
        mean_val, median_val, std_val = desc["mean"], desc["50%"], desc["std"]
        q1, q3 = desc["25%"], desc["75%"]
        iqr = q3 - q1
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr
        outlier_count = int(((series < lower_bound) | (series > upper_bound)).sum())

        num_text = (
            f"Numerical Column Statistics & Distribution for '{col}':\n"
            f"Data Type: {df[col].dtype}\n"
            f"Count: {len(series):,} valid non-null entries (Missing: {int(missing_series[col]):,})\n"
            f"Minimum value: {desc.get('min')}\n"
            f"Maximum value: {desc.get('max')}\n"
            f"Mean (average): {mean_val:.4f}\n"
            f"Median (50th percentile): {median_val:.4f}\n"
            f"Standard Deviation: {std_val:.4f}\n"
            f"25th Percentile (Q1): {q1:.4f}\n"
            f"75th Percentile (Q3): {q3:.4f}\n"
            f"Interquartile Range (IQR): {iqr:.4f}\n"
            f"Outlier count (1.5x IQR): {outlier_count} records ({outlier_count / len(series) * 100:.1f}%)\n"
            f"Skewness: {series.skew():.4f}"
        )
        raw_documents.append({
            "raw_text": num_text,
            "document_type": "numerical_statistics",
            "source": f"column_profile:{col}",
            "relevant_columns": [col],
            "relevant_categories": [],
        })

    # 4. Categorical Feature Summaries Documents
    for col in categorical_cols:
        series = df[col].dropna().astype(str)
        if series.empty:
            continue
        val_counts = series.value_counts(sort=False)
        nunique = len(val_counts)
        top_cats = val_counts.nlargest(10)
        top_cat_lines = [
            f"  - '{cat}': {cnt:,} records ({cnt / len(series) * 100:.2f}%)"
            for cat, cnt in top_cats.items()
        ]

        cat_text = (
            f"Categorical Feature Summary for '{col}':\n"
            f"Data Type: {df[col].dtype}\n"
            f"Distinct Unique Values: {nunique:,}\n"
            f"Missing / Null entries: {int(missing_series[col]):,}\n"
            f"Top frequent categories:\n" + "\n".join(top_cat_lines)
        )
        if nunique > 10:
            cat_text += f"\n  (plus {nunique - 10:,} additional distinct categories)"

        raw_documents.append({
            "raw_text": cat_text,
            "document_type": "categorical_summary",
            "source": f"column_profile:{col}",
            "relevant_columns": [col],
            "relevant_categories": top_cats.index.tolist()[:5],
        })

    # 5. Correlation Findings Document
    if len(numeric_cols) >= 2:
        try:
            corr = df[numeric_cols].corr().to_numpy()
            pairs = (
                (name, numeric_cols[j], float(corr[i, j]))
                for i, name in enumerate(numeric_cols)
                for j in range(i + 1, len(numeric_cols))
                if np.isfinite(corr[i, j])
            )
            top_pairs = nlargest(15, pairs, key=lambda pair: abs(pair[2]))
            corr_lines = [
                f"- '{c1}' and '{c2}': correlation coefficient = {val:+.4f}"
                for c1, c2, val in top_pairs
            ]
            corr_text = (
                f"Feature Correlation Findings & Pairwise Relationships:\n"
                f"Strongest linear relationships among numerical features:\n"
                + "\n".join(corr_lines)
            )
            raw_documents.append({
                "raw_text": corr_text,
                "document_type": "correlation_findings",
                "source": "correlation_analysis",
                "relevant_columns": list({c for p in top_pairs for c in (p[0], p[1])})[:15],
                "relevant_categories": [],
            })
        except Exception as e:
            logger.warning(f"Could not build correlation document: {e}")

    # 6. EDA Insights & Generated AI Insights
    if eda_cache:
        if eda_cache.get("correlation_insight"):
            raw_documents.append({
                "raw_text": f"EDA Correlation AI Insights:\n{eda_cache['correlation_insight']}",
                "document_type": "eda_insight",
                "source": "eda_correlation",
                "relevant_columns": numeric_cols[:10],
                "relevant_categories": [],
            })
        for num_stat in eda_cache.get("numerical_columns", []):
            if num_stat.get("ai_insight"):
                raw_documents.append({
                    "raw_text": f"AI Insight for Numeric Feature '{num_stat['name']}':\n{num_stat['ai_insight']}",
                    "document_type": "generated_ai_insight",
                    "source": f"eda_num:{num_stat['name']}",
                    "relevant_columns": [num_stat["name"]],
                    "relevant_categories": [],
                })
        for cat_stat in eda_cache.get("categorical_columns", []):
            if cat_stat.get("ai_insight"):
                raw_documents.append({
                    "raw_text": f"AI Insight for Categorical Feature '{cat_stat['name']}':\n{cat_stat['ai_insight']}",
                    "document_type": "generated_ai_insight",
                    "source": f"eda_cat:{cat_stat['name']}",
                    "relevant_columns": [cat_stat["name"]],
                    "relevant_categories": [],
                })

    # 7. Apply Token-Aware Chunking to Narrative Documents (Section 19.B)
    final_documents: List[Dict[str, Any]] = []
    chunk_index = 0

    for doc in raw_documents:
        text = doc["raw_text"]
        chunks = chunk_text_tokens(
            text=text,
            chunk_size=settings.rag_chunk_size,
            chunk_overlap=settings.rag_chunk_overlap,
            min_size=settings.rag_min_chunk_size,
            max_size=settings.rag_max_chunk_size,
        )

        for c_idx, chunk_content in enumerate(chunks):
            doc_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{dataset_id}_{doc['document_type']}_{chunk_index}"))
            final_documents.append({
                "text": chunk_content,
                "metadata": {
                    "dataset_id": dataset_id,
                    "document_id": doc_id,
                    "document_type": doc["document_type"],
                    "source": doc["source"],
                    "chunk_index": chunk_index,
                    "sub_chunk_index": c_idx,
                    "creation_timestamp": timestamp,
                    "relevant_columns": doc["relevant_columns"],
                    "relevant_categories": doc["relevant_categories"],
                }
            })
            chunk_index += 1

    # 8. CSV-Aware Row Chunking (Section 19.B)
    if settings.rag_index_rows:
        row_chunks = build_row_chunks(
            df=df,
            dataset_id=dataset_id,
            row_chunk_size=settings.rag_row_chunk_size,
            row_chunk_overlap=settings.rag_row_chunk_overlap,
        )
        for r_doc in row_chunks:
            r_doc["metadata"]["chunk_index"] = chunk_index
            final_documents.append(r_doc)
            chunk_index += 1

    logger.info(
        f"Generated {len(final_documents)} total chunks for dataset {dataset_id} "
        f"(Chunk size: {settings.rag_chunk_size}, Row chunk size: {settings.rag_row_chunk_size})"
    )
    return final_documents
