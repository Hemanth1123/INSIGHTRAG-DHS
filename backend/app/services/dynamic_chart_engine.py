"""
dynamic_chart_engine.py — Produces interactive Plotly JSON configurations.
Supports:
  - Vertical Bar & Ranked Horizontal Bar Charts
  - Time-series and Trend Line Charts
  - Pie / Donut Charts
  - Histograms with Distribution bins
  - Scatter plots (with optional color dimensions)
  - Box plots (univariate or grouped by category)
  - Correlation Heatmaps
Styled to match the application's dark mode UI palette.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, List, Optional
from app.services.analytics_engine import find_column

# Application theme colors
DARK_LAYOUT = {
    "paper_bgcolor": "rgba(0,0,0,0)",
    "plot_bgcolor": "rgba(0,0,0,0)",
    "font": {"color": "#b7bccb", "family": "Inter, system-ui, sans-serif", "size": 12},
    "margin": {"t": 40, "r": 20, "b": 50, "l": 60},
    "xaxis": {"gridcolor": "#2b2f3c", "zerolinecolor": "#2b2f3c"},
    "yaxis": {"gridcolor": "#2b2f3c", "zerolinecolor": "#2b2f3c"},
    "colorway": ["#f2b84b", "#38bdf8", "#818cf8", "#fb7185", "#34d399", "#a855f7"],
}


def build_bar_chart(
    df: pd.DataFrame,
    cat_col: str,
    val_col: Optional[str] = None,
    agg: str = "sum",
    horizontal: bool = False,
    top_n: int = 10,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    c_col = find_column(df, cat_col)
    if not c_col:
        raise ValueError(f"Category column '{cat_col}' not found.")

    v_col = find_column(df, val_col) if val_col else None

    if v_col and pd.api.types.is_numeric_dtype(df[v_col]):
        grouped = df.groupby(c_col)[v_col].agg(agg).reset_index()
        metric_name = f"{agg.title()} of {v_col}"
    else:
        grouped = df[c_col].value_counts().reset_index()
        grouped.columns = [c_col, "Count"]
        metric_name = "Count"

    # Sort descending
    grouped = grouped.sort_values(by=grouped.columns[1], ascending=False).head(top_n)

    categories = [str(c) for c in grouped[c_col].tolist()]
    values = [float(v) if pd.notna(v) else 0 for v in grouped.iloc[:, 1].tolist()]

    if horizontal:
        # Reverse so highest is at the top in horizontal orientation
        categories.reverse()
        values.reverse()
        data = [
            {
                "type": "bar",
                "x": values,
                "y": categories,
                "orientation": "h",
                "marker": {
                    "color": "#f2b84b",
                    "line": {"color": "#d97706", "width": 1},
                },
                "text": [f"{v:,.2f}" for v in values],
                "textposition": "auto",
            }
        ]
        layout = {
            **DARK_LAYOUT,
            "title": {"text": title or f"Top {top_n} {c_col} by {metric_name}"},
            "xaxis": {**DARK_LAYOUT["xaxis"], "title": metric_name},
            "yaxis": {**DARK_LAYOUT["yaxis"], "title": c_col, "automargin": True},
        }
    else:
        data = [
            {
                "type": "bar",
                "x": categories,
                "y": values,
                "marker": {
                    "color": "#f2b84b",
                    "line": {"color": "#d97706", "width": 1},
                },
                "text": [f"{v:,.2f}" for v in values],
                "textposition": "auto",
            }
        ]
        layout = {
            **DARK_LAYOUT,
            "title": {"text": title or f"{metric_name} by {c_col}"},
            "xaxis": {**DARK_LAYOUT["xaxis"], "title": c_col, "tickangle": -30},
            "yaxis": {**DARK_LAYOUT["yaxis"], "title": metric_name},
        }

    return {"type": "plotly", "data": data, "layout": layout}


def build_line_chart(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    agg: str = "mean",
    title: Optional[str] = None,
) -> Dict[str, Any]:
    actual_x = find_column(df, x_col)
    actual_y = find_column(df, y_col)

    if not actual_x or not actual_y:
        raise ValueError("Invalid x or y columns for line chart.")

    temp_df = df[[actual_x, actual_y]].dropna().copy()

    # Try parsing date
    try:
        temp_df[actual_x] = pd.to_datetime(temp_df[actual_x], errors="ignore")
    except Exception:
        pass

    grouped = temp_df.groupby(actual_x)[actual_y].agg(agg).reset_index()
    grouped = grouped.sort_values(by=actual_x)

    x_vals = [str(x) for x in grouped[actual_x].tolist()]
    y_vals = [float(y) if pd.notna(y) else 0 for y in grouped[actual_y].tolist()]

    data = [
        {
            "type": "scatter",
            "mode": "lines+markers",
            "x": x_vals,
            "y": y_vals,
            "line": {"color": "#38bdf8", "width": 3, "shape": "spline"},
            "marker": {"size": 6, "color": "#f2b84b"},
        }
    ]

    layout = {
        **DARK_LAYOUT,
        "title": {"text": title or f"{actual_y} Trend over {actual_x}"},
        "xaxis": {**DARK_LAYOUT["xaxis"], "title": actual_x},
        "yaxis": {**DARK_LAYOUT["yaxis"], "title": f"{agg.title()} of {actual_y}"},
    }

    return {"type": "plotly", "data": data, "layout": layout}


def build_pie_chart(
    df: pd.DataFrame,
    cat_col: str,
    val_col: Optional[str] = None,
    agg: str = "sum",
    top_n: int = 7,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    c_col = find_column(df, cat_col)
    if not c_col:
        raise ValueError(f"Column '{cat_col}' not found.")

    v_col = find_column(df, val_col) if val_col else None

    if v_col and pd.api.types.is_numeric_dtype(df[v_col]):
        grouped = df.groupby(c_col)[v_col].agg(agg).reset_index()
        metric_name = v_col
    else:
        grouped = df[c_col].value_counts().reset_index()
        grouped.columns = [c_col, "Count"]
        metric_name = "Share"

    grouped = grouped.sort_values(by=grouped.columns[1], ascending=False)

    top_slice = grouped.head(top_n)
    remaining = grouped.iloc[top_n:]

    labels = [str(l) for l in top_slice[c_col].tolist()]
    values = [float(v) for v in top_slice.iloc[:, 1].tolist()]

    if not remaining.empty:
        other_sum = float(remaining.iloc[:, 1].sum())
        labels.append("Other")
        values.append(other_sum)

    data = [
        {
            "type": "pie",
            "labels": labels,
            "values": values,
            "hole": 0.4,  # Modern Donut style
            "textinfo": "label+percent",
            "hoverinfo": "label+value+percent",
            "marker": {
                "colors": ["#f2b84b", "#38bdf8", "#818cf8", "#fb7185", "#34d399", "#a855f7", "#64748b"]
            },
        }
    ]

    layout = {
        **DARK_LAYOUT,
        "title": {"text": title or f"Composition of {c_col} by {metric_name}"},
        "showlegend": True,
    }

    return {"type": "plotly", "data": data, "layout": layout}


def build_histogram(
    df: pd.DataFrame,
    num_col: str,
    nbins: int = 30,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    actual_col = find_column(df, num_col)
    if not actual_col or not pd.api.types.is_numeric_dtype(df[actual_col]):
        raise ValueError(f"Numeric column '{num_col}' not found.")

    vals = df[actual_col].to_numpy(dtype=float, na_value=np.nan)
    vals = vals[np.isfinite(vals)]
    scale = float(np.max(np.abs(vals))) if vals.size else 1.0
    scale = scale or 1.0
    counts, edges = np.histogram(vals / scale, bins=nbins) if vals.size else ([], [])
    if vals.size and vals.min() == vals.max():
        categories = [f"{vals[0]:.8g}"]
        counts = [len(vals)]
    else:
        categories = [f"{a * scale:.8g} to {b * scale:.8g}" for a, b in zip(edges, edges[1:])]

    data = [
        {
            "type": "bar",
            "x": categories,
            "y": list(map(int, counts)),
            "hovertemplate": "%{x}<br>Frequency: %{y}<extra></extra>",
            "marker": {
                "color": "#818cf8",
                "line": {"color": "#6366f1", "width": 1},
            },
            "opacity": 0.85,
        }
    ]

    layout = {
        **DARK_LAYOUT,
        "title": {"text": title or f"Distribution of {actual_col}"},
        "xaxis": {**DARK_LAYOUT["xaxis"], "title": actual_col},
        "yaxis": {**DARK_LAYOUT["yaxis"], "title": "Frequency"},
        "bargap": 0.05,
    }

    return {"type": "plotly", "data": data, "layout": layout}


def build_scatter(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    color_col: Optional[str] = None,
    title: Optional[str] = None,
    max_points: int = 1000,
) -> Dict[str, Any]:
    c1 = find_column(df, x_col)
    c2 = find_column(df, y_col)

    if not c1 or not c2:
        raise ValueError("Invalid x and y columns for scatter plot.")

    sample_df = df[[c1, c2]].replace([np.inf, -np.inf], np.nan).dropna()
    available = len(sample_df)
    if len(sample_df) > max_points:
        sample_df = sample_df.sample(max_points, random_state=42)

    data = [
        {
            "type": "scatter",
            "mode": "markers",
            "x": sample_df[c1].tolist(),
            "y": sample_df[c2].tolist(),
            "marker": {
                "color": "#38bdf8",
                "size": 7,
                "opacity": 0.7,
                "line": {"color": "#0284c7", "width": 1},
            },
        }
    ]

    layout = {
        **DARK_LAYOUT,
        "title": {"text": title or f"{c2} vs {c1}"},
        "xaxis": {**DARK_LAYOUT["xaxis"], "title": c1},
        "yaxis": {**DARK_LAYOUT["yaxis"], "title": c2},
    }

    return {"type": "plotly", "data": data, "layout": layout, "available_points": available}


def build_boxplot(
    df: pd.DataFrame,
    num_col: str,
    cat_col: Optional[str] = None,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    n_col = find_column(df, num_col)
    if not n_col:
        raise ValueError(f"Numeric column '{num_col}' not found.")

    c_col = find_column(df, cat_col) if cat_col else None

    if c_col:
        # Grouped box plot by category
        top_cats = df[c_col].value_counts().head(8).index.tolist()
        sub_df = df.loc[df[c_col].isin(top_cats), list(dict.fromkeys([n_col, c_col]))].dropna()
        sub_df = sub_df.loc[np.isfinite(sub_df[n_col])]
        data = []
        for cat in top_cats:
            cat_vals = sub_df[sub_df[c_col] == cat][n_col].tolist()
            data.append({
                "type": "box",
                "y": cat_vals,
                "name": str(cat),
                "boxpoints": "outliers",
            })
        layout = {
            **DARK_LAYOUT,
            "title": {"text": title or f"{n_col} Distribution by {c_col}"},
            "yaxis": {**DARK_LAYOUT["yaxis"], "title": n_col},
        }
    else:
        series = df[n_col].dropna()
        vals = series[np.isfinite(series)].tolist()
        data = [
            {
                "type": "box",
                "y": vals,
                "name": n_col,
                "marker": {"color": "#fb7185"},
                "boxpoints": "outliers",
            }
        ]
        layout = {
            **DARK_LAYOUT,
            "title": {"text": title or f"Boxplot of {n_col}"},
            "yaxis": {**DARK_LAYOUT["yaxis"], "title": n_col},
        }

    return {"type": "plotly", "data": data, "layout": layout}


def build_heatmap(
    df: pd.DataFrame,
    cols: Optional[List[str]] = None,
    title: Optional[str] = None,
) -> Dict[str, Any]:
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    if len(numeric_cols) < 2:
        raise ValueError("At least 2 numeric columns required for heatmap.")

    if cols:
        valid_cols = [c for c in cols if c in numeric_cols]
        if len(valid_cols) >= 2:
            numeric_cols = valid_cols

    # Limit to top 15 numeric columns to keep chart crisp
    numeric_df = df[list(numeric_cols[:15])]

    corr = numeric_df.corr().round(2)
    col_names = corr.columns.tolist()
    z_vals = corr.astype(object).where(corr.notna(), None).values.tolist()

    data = [
        {
            "type": "heatmap",
            "x": col_names,
            "y": col_names,
            "z": z_vals,
            "colorscale": "RdBu",
            "zmin": -1,
            "zmax": 1,
            "reversescale": True,
            "hoverongaps": False,
        }
    ]

    layout = {
        **DARK_LAYOUT,
        "title": {"text": title or "Feature Correlation Heatmap"},
        "xaxis": {**DARK_LAYOUT["xaxis"], "tickangle": -45},
        "yaxis": {**DARK_LAYOUT["yaxis"], "automargin": True},
    }

    return {"type": "plotly", "data": data, "layout": layout}
