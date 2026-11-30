"""
query_router.py — Intelligent Query Routing layer.
Analyzes user intent, column schema, and conversational context to classify queries into:
  - CONTEXTUAL: Vector similarity search + LLM explanation
  - ANALYTICAL: Programmatic Pandas calculation + exact numeric reporting
  - VISUALIZATION: Plotly interactive graph generation + statistical aggregation
  - HYBRID: Combined Pandas analytics, Qdrant retrieval, and LLM synthesis
Never executes arbitrary code. Produces structured execution plans.
"""

import json
import re
import pandas as pd
from typing import Dict, Any, List, Optional
from loguru import logger
from app.services import gemini_client
from app.services.analytics_engine import find_column

ROUTER_SYSTEM_PROMPT = """You are an intelligent data science query routing compiler.
Your job is to analyze a user's question about a dataset and output a strict JSON execution plan.

The dataset columns and types are:
{columns_schema}

Categorize the user's query into one of four query_types:
1. "visualization": The user explicitly asks to plot, graph, chart, draw, or visualize data.
2. "analytical": The user asks for a numerical computation (sum, average, total, median, min, max, count, highest, lowest, top N, group by, compare numbers).
3. "contextual": The user asks about what the dataset is, schema/column meanings, overview, missing values summary, data source, or general description.
4. "hybrid": The user asks a high-level investigative question (e.g., "why did revenue drop?", "what patterns exist?", "explain performance across regions") requiring both data calculation and context.

Output format (STRICT JSON ONLY, no markdown, no other text):
{
  "query_type": "visualization | analytical | contextual | hybrid",
  "intent": "summary | metric | group_by | comparison | top_n | correlation | trend | distribution | chart | general",
  "chart_type": "bar | horizontal_bar | line | pie | histogram | scatter | box | heatmap | none",
  "target_column": "exact column name or null",
  "secondary_column": "exact column name or null",
  "group_by_column": "exact column name or null",
  "aggregation_function": "sum | mean | median | min | max | count | unique_count | null",
  "filters": [],
  "top_n": 10,
  "comparison_values": null,
  "needs_rag_context": true
}
"""


def _is_id_column(col: str) -> bool:
    """Return True if column name looks like an identifier rather than a summable metric."""
    tokens = re.findall(r"[a-z0-9]+", col.lower())
    if not tokens:
        return False
    return tokens[-1] in ("id", "idx", "index", "uuid", "code") or col.lower() in ("sno", "srno", "row_id")


def _match_mentioned_columns(q: str, all_cols: List[str]) -> List[str]:
    """Match column names mentioned in the query via exact or token/stem overlap."""
    q_words = re.findall(r"[a-z0-9]+", q)
    scored: List[tuple[int, str]] = []

    for c in all_cols:
        c_lower = c.lower()
        if c_lower in q:
            scored.append((3, c))
            continue

        col_tokens = [t for t in re.findall(r"[a-z0-9]+", c_lower) if len(t) >= 3]
        if not col_tokens:
            continue

        # Score exact token matches and stem/prefix matches (e.g. 'remote' <-> 'remotely')
        hits = 0
        for ct in col_tokens:
            if ct in q_words:
                hits += 2
            elif len(ct) >= 5 and any(qw.startswith(ct[:5]) or ct.startswith(qw[:5]) for qw in q_words if len(qw) >= 5):
                hits += 2

        if hits > 0 and not _is_id_column(c):
            scored.append((hits, c))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored]


def heuristic_route(query: str, df: pd.DataFrame) -> Dict[str, Any]:
    """Fast, deterministic fallback router using regex and keyword rules."""
    q = query.lower().strip()
    numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()
    non_id_numeric_cols = [c for c in numeric_cols if not _is_id_column(c)] or numeric_cols
    categorical_cols = df.select_dtypes(include=["object", "category", "string"]).columns.tolist()
    all_cols = df.columns.tolist()

    mentioned_cols = _match_mentioned_columns(q, all_cols)

    # 1. Visualization
    is_viz = any(w in q for w in ["plot", "chart", "graph", "histogram", "visualize", "show me a plot", "bar chart", "line chart", "scatter", "heatmap", "boxplot", "pie chart"])
    if is_viz:
        chart_type = "bar"
        if "histogram" in q or "distribution" in q:
            chart_type = "histogram"
        elif "line" in q or "trend" in q:
            chart_type = "line"
        elif "pie" in q:
            chart_type = "pie"
        elif "scatter" in q:
            chart_type = "scatter"
        elif "box" in q:
            chart_type = "box"
        elif "heatmap" in q or "correlation" in q:
            chart_type = "heatmap"
        elif "top" in q:
            chart_type = "horizontal_bar"

        target_col = None
        group_col = None
        for c in mentioned_cols:
            if c in numeric_cols and not target_col:
                target_col = c
            elif c in categorical_cols and not group_col:
                group_col = c

        if not target_col and non_id_numeric_cols:
            target_col = non_id_numeric_cols[0]
        if not group_col and categorical_cols:
            group_col = categorical_cols[0]

        return {
            "query_type": "visualization",
            "intent": "chart",
            "chart_type": chart_type,
            "target_column": target_col,
            "secondary_column": None,
            "group_by_column": group_col,
            "aggregation_function": "sum",
            "filters": [],
            "top_n": 10,
            "comparison_values": None,
            "needs_rag_context": True,
        }

    # 2. Contextual
    is_contextual = any(w in q for w in ["summarize", "summary", "overview", "what is this data", "explain the columns", "about this dataset", "what does this data represent", "missing values"])
    if is_contextual:
        return {
            "query_type": "contextual",
            "intent": "summary",
            "chart_type": "none",
            "target_column": None,
            "secondary_column": None,
            "group_by_column": None,
            "aggregation_function": None,
            "filters": [],
            "top_n": 10,
            "comparison_values": None,
            "needs_rag_context": True,
        }

    # 3. Analytical
    is_analytical = any(w in q for w in ["average", "mean", "total", "sum", "highest", "lowest", "maximum", "minimum", "max", "min", "median", "top 5", "top 10", "count", "how many", "number of", "which product", "which category", "which region", "compare"])
    if is_analytical:
        is_count_query = any(w in q for w in ["how many", "count", "number of"])
        if is_count_query:
            agg = "count"
        elif any(w in q for w in ["average", "mean", "avg"]):
            agg = "mean"
        elif any(w in q for w in ["highest", "max", "maximum", "best"]):
            agg = "max"
        elif any(w in q for w in ["lowest", "min", "minimum", "worst"]):
            agg = "min"
        else:
            agg = "sum"

        target_col = None
        group_col = None
        for c in mentioned_cols:
            if c in numeric_cols and not target_col:
                target_col = c
            elif c in categorical_cols and not group_col:
                group_col = c

        if is_count_query:
            if group_col:
                intent = "group_by"
                target_col = None  # Group-by count over the matched categorical column
            else:
                intent = "metric"
                if not target_col:
                    target_col = categorical_cols[0] if categorical_cols else (all_cols[0] if all_cols else None)
        else:
            if not target_col and non_id_numeric_cols:
                target_col = non_id_numeric_cols[0]
            intent = "group_by" if (group_col or any(w in q for w in ["by", "per", "which", "best", "performing", "ranked"])) else "metric"

        return {
            "query_type": "analytical",
            "intent": intent,
            "chart_type": "horizontal_bar" if intent == "group_by" else "none",
            "target_column": target_col,
            "secondary_column": None,
            "group_by_column": group_col if intent == "group_by" else None,
            "aggregation_function": agg,
            "filters": [],
            "top_n": 10,
            "comparison_values": None,
            "needs_rag_context": True,
        }

    # 4. Default to Hybrid
    return {
        "query_type": "hybrid",
        "intent": "general",
        "chart_type": "none",
        "target_column": non_id_numeric_cols[0] if non_id_numeric_cols else None,
        "secondary_column": None,
        "group_by_column": categorical_cols[0] if categorical_cols else None,
        "aggregation_function": "mean",
        "filters": [],
        "top_n": 10,
        "comparison_values": None,
        "needs_rag_context": True,
    }


def route_query(
    query: str,
    df: pd.DataFrame,
    conversation_history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Classify query intent and determine parameter bindings.
    Fast-paths clear analytical, visualization, and contextual queries via deterministic heuristics (<1ms).
    Uses LLM routing only for ambiguous hybrid/general queries.
    """
    # Fast-path deterministic routing to eliminate an unnecessary LLM round-trip
    heuristic_plan = heuristic_route(query, df)
    if heuristic_plan.get("query_type") in ("analytical", "visualization", "contextual"):
        logger.info(
            f"Query fast-path routed: {heuristic_plan.get('query_type')} ({heuristic_plan.get('intent')})"
        )
        return heuristic_plan

    columns_info = [
        f"{c} ({df[c].dtype}, unique={df[c].nunique()})"
        for c in df.columns[:30]
    ]
    schema_str = "\n".join(columns_info)

    history_context = ""
    if conversation_history:
        recent = conversation_history[-4:]
        history_context = "\nRecent Conversation Turns:\n" + "\n".join(
            f"{m.get('role', 'user')}: {m.get('content', '')[:100]}" for m in recent
        )

    prompt = (
        f"Columns:\n{schema_str}\n"
        f"{history_context}\n\n"
        f"User Query: \"{query}\"\n\n"
        f"Determine the query plan JSON:"
    )

    try:
        raw_response = gemini_client.generate_text(
            prompt,
            system_instruction=ROUTER_SYSTEM_PROMPT.replace("{columns_schema}", schema_str),
            max_tokens=250,
            temperature=0.0,
        )
        # Clean response
        clean_json = raw_response.strip()
        if clean_json.startswith("```"):
            clean_json = re.sub(r"^```(?:json)?\n?", "", clean_json)
            clean_json = re.sub(r"\n?```$", "", clean_json)

        plan = json.loads(clean_json.strip())
        logger.info(f"Query plan from LLM: {plan.get('query_type')} ({plan.get('intent')})")
        return plan
    except Exception as e:
        logger.warning(f"LLM query routing failed ({e}), using heuristic router.")
        return heuristic_plan
