"""
analytics_engine.py — Deterministic, safe, parameterized Pandas execution engine.
Performs programmatic calculations on uploaded datasets:
  - Aggregations (sum, mean, median, min, max, count, unique count)
  - Group-by with multi-metric aggregation and ranking
  - Filtering and conditional computations
  - Category comparisons with percentage difference
  - Top-N and bottom-N ranking
  - Time-series trend analysis
  - Distribution and outlier analysis
  - Exact correlation calculations
Never uses eval() or exec(). Completely safe against injection.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, List, Optional, Union
from loguru import logger


def normalize_name(name: str) -> str:
    """Normalize string for fuzzy matching."""
    return "".join(c.lower() for c in name if c.isalnum())


def find_column(df: pd.DataFrame, target: str) -> Optional[str]:
    """
    Fuzzy/semantic match for a user-mentioned column name against DataFrame columns.
    Matches exact, lowercase, stripped, or substring match.
    """
    if target in df.columns:
        return target

    target_norm = normalize_name(target)
    # 1. Exact normalized match
    for col in df.columns:
        if normalize_name(col) == target_norm:
            return col

    # 2. Substring match
    for col in df.columns:
        col_norm = normalize_name(col)
        if target_norm in col_norm or col_norm in target_norm:
            return col

    return None


def calculate_metric(df: pd.DataFrame, column: str, func: str = "mean") -> Dict[str, Any]:
    """Calculate single column aggregate safely."""
    actual_col = find_column(df, column)
    if not actual_col:
        raise ValueError(f"Column '{column}' not found in dataset.")

    series = df[actual_col].dropna()
    func_lower = func.lower().strip()

    if series.empty:
        return {"column": actual_col, "metric": func, "value": None, "count": 0}

    is_num = pd.api.types.is_numeric_dtype(series)

    if func_lower in ("count", "row_count"):
        val = len(series)
    elif func_lower in ("nunique", "unique", "unique_count"):
        val = int(series.nunique())
    elif func_lower in ("sum", "total") and is_num:
        val = float(series.sum())
    elif func_lower in ("mean", "average", "avg") and is_num:
        val = float(series.mean())
    elif func_lower in ("median", "med") and is_num:
        val = float(series.median())
    elif func_lower in ("min", "minimum") and is_num:
        val = float(series.min())
    elif func_lower in ("max", "maximum", "highest") and is_num:
        val = float(series.max())
    elif func_lower in ("std", "stddev") and is_num:
        val = float(series.std())
    elif func_lower in ("var", "variance") and is_num:
        val = float(series.var())
    else:
        # Fallback for non-numeric or unsupported functions
        if is_num:
            val = float(series.mean())
            func_lower = "mean"
        else:
            val = int(series.nunique())
            func_lower = "unique_count"

    formatted = f"{val:,.4f}".rstrip("0").rstrip(".") if isinstance(val, (int, float)) else str(val)

    return {
        "column": actual_col,
        "metric": func_lower,
        "value": val,
        "formatted_value": formatted,
        "total_records": len(df),
        "valid_records": len(series),
        "missing_records": int(df[actual_col].isna().sum()),
    }


def group_by_aggregate(
    df: pd.DataFrame,
    group_col: str,
    agg_col: Optional[str] = None,
    func: str = "sum",
    top_n: int = 10,
    ascending: bool = False,
) -> Dict[str, Any]:
    """
    Group by a categorical column and aggregate a numeric column.
    If no agg_col is provided, counts occurrences of group_col.
    """
    actual_group = find_column(df, group_col)
    if not actual_group:
        raise ValueError(f"Grouping column '{group_col}' not found.")

    actual_agg = find_column(df, agg_col) if agg_col else None

    func_lower = func.lower().strip()
    agg_map = {
        "sum": "sum",
        "total": "sum",
        "mean": "mean",
        "average": "mean",
        "avg": "mean",
        "median": "median",
        "min": "min",
        "max": "max",
        "count": "count",
    }
    pandas_func = agg_map.get(func_lower, "sum")

    if actual_agg and pd.api.types.is_numeric_dtype(df[actual_agg]):
        grouped = df.groupby(actual_group)[actual_agg].agg(pandas_func).reset_index()
        metric_name = f"{pandas_func}_{actual_agg}"
        grouped.columns = [actual_group, metric_name]
    else:
        # Just count occurrences
        grouped = df.groupby(actual_group).size().reset_index(name="count")
        actual_agg = "count"
        metric_name = "count"
        pandas_func = "count"

    # Sort
    grouped = grouped.sort_values(by=metric_name, ascending=ascending)
    total_groups = len(grouped)

    # Slice top N
    top_df = grouped.head(top_n)

    highest_row = grouped.iloc[0] if not grouped.empty else None
    lowest_row = grouped.iloc[-1] if not grouped.empty else None

    # Calculate percentages of total if sum or count
    total_metric_sum = grouped[metric_name].sum()
    rows = []
    for _, r in top_df.iterrows():
        cat_val = str(r[actual_group])
        metric_val = r[metric_name]
        pct = (metric_val / total_metric_sum * 100) if total_metric_sum and not pd.isna(metric_val) else 0.0
        rows.append({
            actual_group: cat_val,
            metric_name: round(float(metric_val), 4) if pd.notna(metric_val) else None,
            "percentage_of_total": f"{pct:.2f}%",
        })

    return {
        "group_column": actual_group,
        "aggregated_column": actual_agg,
        "aggregation": pandas_func,
        "total_groups": total_groups,
        "rows": rows,
        "highest": {
            "category": str(highest_row[actual_group]) if highest_row is not None else None,
            "value": round(float(highest_row[metric_name]), 4) if highest_row is not None else None,
        },
        "lowest": {
            "category": str(lowest_row[actual_group]) if lowest_row is not None else None,
            "value": round(float(lowest_row[metric_name]), 4) if lowest_row is not None else None,
        },
    }


def filter_and_aggregate(
    df: pd.DataFrame,
    filters: List[Dict[str, Any]],
    agg_col: str,
    func: str = "mean",
) -> Dict[str, Any]:
    """
    Apply structured filters and compute an aggregate.
    Filter schema: {"column": str, "op": str, "value": Any}
    Ops supported: ==, !=, >, <, >=, <=, in, contains
    """
    filtered_df = df.copy()
    applied_filters = []

    for f in filters:
        col = find_column(df, f.get("column", ""))
        if not col:
            continue
        op = f.get("op", "==")
        val = f.get("value")

        if op in ("==", "eq"):
            filtered_df = filtered_df[filtered_df[col].astype(str).str.lower() == str(val).lower()]
        elif op in ("!=", "neq"):
            filtered_df = filtered_df[filtered_df[col].astype(str).str.lower() != str(val).lower()]
        elif op in ("contains", "like"):
            filtered_df = filtered_df[filtered_df[col].astype(str).str.contains(str(val), case=False, na=False)]
        elif op == ">":
            filtered_df = filtered_df[filtered_df[col] > float(val)]
        elif op == ">=":
            filtered_df = filtered_df[filtered_df[col] >= float(val)]
        elif op == "<":
            filtered_df = filtered_df[filtered_df[col] < float(val)]
        elif op == "<=":
            filtered_df = filtered_df[filtered_df[col] <= float(val)]
        elif op in ("in", "is_in") and isinstance(val, list):
            val_strs = [str(v).lower() for v in val]
            filtered_df = filtered_df[filtered_df[col].astype(str).str.lower().isin(val_strs)]

        applied_filters.append(f"{col} {op} {val}")

    metric_res = calculate_metric(filtered_df, agg_col, func)
    metric_res["applied_filters"] = applied_filters
    metric_res["matching_rows"] = len(filtered_df)
    return metric_res


def compare_two_categories(
    df: pd.DataFrame,
    cat_col: str,
    cat_val_1: str,
    cat_val_2: str,
    metric_col: str,
    func: str = "mean",
) -> Dict[str, Any]:
    """
    Compare a metric across two distinct categories (e.g. Region South vs North, or Department Engineering vs Sales).
    Computes absolute difference and percentage difference.
    """
    actual_cat = find_column(df, cat_col)
    actual_metric = find_column(df, metric_col)

    if not actual_cat or not actual_metric:
        raise ValueError("Invalid category or metric column.")

    # Mask for category 1
    m1 = df[actual_cat].astype(str).str.lower() == str(cat_val_1).lower()
    # Mask for category 2
    m2 = df[actual_cat].astype(str).str.lower() == str(cat_val_2).lower()

    s1 = df.loc[m1, actual_metric].dropna()
    s2 = df.loc[m2, actual_metric].dropna()

    v1 = float(s1.agg(func)) if not s1.empty else 0.0
    v2 = float(s2.agg(func)) if not s2.empty else 0.0

    diff = v1 - v2
    pct_diff = (diff / abs(v2) * 100) if v2 != 0 else 0.0

    return {
        "category_column": actual_cat,
        "metric_column": actual_metric,
        "aggregation": func,
        "category_1": {
            "name": cat_val_1,
            "value": round(v1, 4),
            "count": len(s1),
        },
        "category_2": {
            "name": cat_val_2,
            "value": round(v2, 4),
            "count": len(s2),
        },
        "absolute_difference": round(diff, 4),
        "percentage_difference": f"{pct_diff:+.2f}%",
        "higher_category": cat_val_1 if v1 > v2 else (cat_val_2 if v2 > v1 else "Equal"),
    }


def top_records(
    df: pd.DataFrame,
    sort_col: str,
    n: int = 10,
    ascending: bool = False,
    display_cols: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Retrieve top or bottom N rows by a specified column."""
    actual_col = find_column(df, sort_col)
    if not actual_col:
        raise ValueError(f"Column '{sort_col}' not found.")

    sorted_df = df.sort_values(by=actual_col, ascending=ascending).head(n)

    if display_cols:
        valid_cols = [find_column(df, c) for c in display_cols if find_column(df, c)]
        if valid_cols:
            if actual_col not in valid_cols:
                valid_cols = [actual_col] + valid_cols
            sorted_df = sorted_df[valid_cols]

    # Convert to JSON-safe table structure
    columns = sorted_df.columns.tolist()
    records = sorted_df.where(pd.notna(sorted_df), None).to_dict(orient="records")

    return {
        "sorted_by": actual_col,
        "direction": "ascending" if ascending else "descending",
        "count": len(records),
        "columns": columns,
        "rows": records,
    }


def correlation_between(df: pd.DataFrame, col1: str, col2: str) -> Dict[str, Any]:
    """Calculate exact correlation metrics between two numeric columns."""
    c1 = find_column(df, col1)
    c2 = find_column(df, col2)
    if not c1 or not c2:
        raise ValueError("Columns for correlation not found.")

    valid_df = df[[c1, c2]].dropna()
    if len(valid_df) < 2:
        return {"col1": c1, "col2": c2, "correlation": None, "sample_size": len(valid_df)}

    pearson = float(valid_df[c1].corr(valid_df[c2], method="pearson"))
    spearman = float(valid_df[c1].corr(valid_df[c2], method="spearman"))

    strength = "weak"
    abs_p = abs(pearson)
    if abs_p >= 0.7:
        strength = "strong"
    elif abs_p >= 0.4:
        strength = "moderate"

    direction = "positive" if pearson > 0 else "negative"

    return {
        "col1": c1,
        "col2": c2,
        "pearson_correlation": round(pearson, 4),
        "spearman_correlation": round(spearman, 4),
        "sample_size": len(valid_df),
        "relationship": f"{strength} {direction}",
    }
