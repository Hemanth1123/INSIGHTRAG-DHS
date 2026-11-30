from heapq import nlargest
from itertools import combinations, islice

import pandas as pd
import numpy as np
from loguru import logger
from app.services import dynamic_chart_engine, insights, query_router, visualization
from app.models.schemas import ColumnStats, EDAResponse, CustomAnalysis


def _numeric_stats(series: pd.Series) -> dict:
    desc = series.describe()
    mode = series.mode()
    has_values = bool(desc.get("count", 0))
    return {
        "count": int(desc.get("count", 0)),
        "mean": round(float(desc["mean"]), 4) if has_values else None,
        "median": round(float(desc["50%"]), 4) if has_values else None,
        "mode": float(mode.iloc[0]) if not mode.empty else None,
        "std": round(float(desc["std"]), 4) if has_values else None,
        "variance": round(float(series.var()), 4) if has_values else None,
        "skewness": round(float(series.skew()), 4) if has_values else None,
        "kurtosis": round(float(series.kurt()), 4) if has_values else None,
        "min": float(desc.get("min")) if "min" in desc else None,
        "max": float(desc.get("max")) if "max" in desc else None,
        "q1": round(float(desc["25%"]), 4) if has_values else None,
        "q3": round(float(desc["75%"]), 4) if has_values else None,
        "missing": int(series.isna().sum()),
    }


def _categorical_stats(series: pd.Series) -> dict:
    vc = series.value_counts(dropna=True)
    return {
        "unique_values": int((vc > 0).sum()),
        "top_categories": vc.head(10).to_dict(),
        "missing": int(series.isna().sum()),
    }


def _prepare_df_for_eda(df: pd.DataFrame) -> pd.DataFrame:
    """Return a working copy of df with date columns detected, converted,
    and granularity-reduced when they contain more than 20 unique values.

    Reduction ladder:
      full datetime  → MM-YY string  (if unique > 20)
      MM-YY string   → YYYY string   (if still unique > 20)
    """
    df = df.copy()

    for col in df.columns:
        series = df[col]

        # Already datetime dtype — no conversion needed
        if pd.api.types.is_datetime64_any_dtype(series):
            dt_series = series
        elif series.dtype == object or pd.api.types.is_string_dtype(series):
            # Try to parse as datetime; accept if ≥80% of non-null values parse OK
            sample = series.dropna().astype(str)
            if sample.empty:
                continue
            parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
            if parsed.notna().mean() < 0.8:
                continue  # Not a date column
            # Convert the full column
            df[col] = pd.to_datetime(series, errors="coerce", format="mixed")
            dt_series = df[col]
        else:
            continue  # Numeric / bool — skip

        dates = dt_series.dropna().unique()
        unique_count = len(dates)

        if unique_count <= 20:
            # Granularity is fine — keep as datetime
            continue

        # Step 1: reduce to MM-YY
        mm_yy = pd.DatetimeIndex(dates).strftime("%m-%y")
        if int(mm_yy.nunique()) <= 20:
            df[col] = dt_series.dt.strftime("%m-%y")
            continue

        # Step 2: still > 20 → reduce to YYYY
        df[col] = dt_series.dt.strftime("%Y")

    return df


def _dataset_summary(df: pd.DataFrame) -> dict:
    return {
        "rows": len(df),
        "columns": len(df.columns),
        "memory_mb": round(df.memory_usage(deep=True).sum() / (1024 * 1024), 3),
        "missing_values_total": int(df.size - df.count().sum()),
        "duplicate_rows": int(df.duplicated().sum()),
    }


def _quick_distributions(df: pd.DataFrame) -> list[dict]:
    """Build small, exact distributions from the full dataset."""
    charts = []
    for column, dtype in df.dtypes.items():
        if (
            not pd.api.types.is_numeric_dtype(dtype)
            or pd.api.types.is_bool_dtype(dtype)
            or pd.api.types.is_complex_dtype(dtype)
            or query_router._is_id_column(str(column))
        ):
            continue
        values = df[column].to_numpy(dtype=float, na_value=np.nan)
        values = values[np.isfinite(values)]
        if not values.size:
            continue
        low, high = values.min(), values.max()
        if low == high:
            continue
        # Normalization avoids overflow when the finite values span a very wide range.
        scale = max(abs(low), abs(high))
        counts, edges = np.histogram(values / scale, bins=8)
        charts.append({
            "title": f"Distribution of {column}",
            "bars": [
                {"label": f"{left * scale:.4g} to {right * scale:.4g}", "count": int(count)}
                for left, right, count in zip(edges, edges[1:], counts)
            ],
        })
        if len(charts) == 2:
            break

    for column, dtype in df.dtypes.items():
        if query_router._is_id_column(str(column)) or not (
            pd.api.types.is_string_dtype(dtype)
            or pd.api.types.is_bool_dtype(dtype)
            or isinstance(dtype, pd.CategoricalDtype)
        ):
            continue
        counts = df[column].value_counts(sort=False)
        counts = counts[counts > 0]
        if 1 < len(counts) <= 45:
            charts.append({
                "title": f"Most common values in {column}",
                "bars": [
                    {"label": str(label), "count": int(count)}
                    for label, count in counts.nlargest(6).items()
                ],
            })
            break
    return charts


def _analysis_metadata(df: pd.DataFrame, summary: dict) -> dict:
    col_metadata = []
    total_rows = len(df)
    for col in df.columns:
        series = df[col]

        # --- Determine column type ---
        if pd.api.types.is_numeric_dtype(series):
            col_type = "numeric"
        elif pd.api.types.is_datetime64_any_dtype(series):
            col_type = "datetime"
        elif pd.api.types.is_bool_dtype(series):
            col_type = "boolean"
        else:
            col_type = "categorical"

        missing_count = int(series.isna().sum())
        unique_count = int(series.nunique(dropna=True))
        missing_pct = round(missing_count / total_rows * 100, 2) if total_rows > 0 else 0.0

        # High-cardinality flag (categorical only)
        is_high_cardinality = (col_type in ("categorical", "boolean")) and (unique_count > 45)

        # --- Per-type stats ---
        col_stats = None
        top_values = None

        if col_type == "numeric":
            non_null = series.dropna()
            if non_null.empty:
                col_stats = {}
            else:
                col_stats = {
                    "min": round(float(non_null.min()), 4),
                    "max": round(float(non_null.max()), 4),
                    "mean": round(float(non_null.mean()), 4),
                    "median": round(float(non_null.median()), 4),
                    "std": round(float(non_null.std()), 4),
                    "skew": round(float(non_null.skew()), 4),
                }

        elif col_type == "datetime":
            non_null = series.dropna()
            if non_null.empty:
                col_stats = {}
            else:
                col_stats = {
                    "min_date": str(non_null.min()),
                    "max_date": str(non_null.max()),
                    "date_range_days": int((non_null.max() - non_null.min()).days),
                }

        else:  # categorical / boolean / reduced-date string
            vc = series.value_counts(dropna=True)
            top_values = {str(k): int(v) for k, v in vc.head(10).items()}

        # --- Sample values (up to 5 non-null) ---
        raw_samples = series.dropna().head(5).tolist()
        sample_vals = [x.item() if hasattr(x, "item") else str(x) for x in raw_samples]

        col_metadata.append({
            "name": col,
            "type": col_type,
            "dtype": str(series.dtype),
            "missing": missing_count,
            "missing_pct": missing_pct,
            "unique": unique_count,
            "is_high_cardinality": is_high_cardinality,
            "stats": col_stats,
            "top_values": top_values,
            "sample_values": sample_vals,
        })

    return {
        "summary": summary,
        "columns": col_metadata,
    }


def _default_analysis_plan(df: pd.DataFrame) -> list[dict]:
    """Provide field coverage and bounded relationship charts independently of AI availability."""
    numeric = [
        column for column in df.select_dtypes(include="number")
        if not query_router._is_id_column(str(column)) and df[column].notna().any()
    ]
    categories = [
        column for column in df.columns
        if column not in numeric
        and not query_router._is_id_column(str(column))
        and df[column].notna().any()
    ]

    def plan(kind, title, columns, plot_type):
        return {
            "type": kind, "title": title, "columns": columns, "plot_type": plot_type, "compact": True,
            "reasoning": "Shows up to 300 complete observations." if plot_type == "scatterplot" else "",
        }

    result = []
    for column in numeric:
        result.append(plan("univariate", f"Distribution of {column}", [column], "histplot"))
        result.append(plan("univariate", f"Box plot of {column}", [column], "boxplot"))
    for column in categories:
        result.append(plan("univariate", f"Most common values in {column}", [column], "countplot"))

    # Interleave columns by distance so the pair limit doesn't concentrate on the first metric.
    numeric_pairs = (
        (numeric[i], numeric[i + distance])
        for distance in range(1, len(numeric))
        for i in range(len(numeric) - distance)
    )
    for left, right in islice(numeric_pairs, 50):
        result.append(plan("bivariate", f"{right} vs {left}", [left, right], "scatterplot"))
    for offset in range(min(24, len(numeric) * len(categories))):
        metric = numeric[offset % len(numeric)]
        group = categories[(offset // len(numeric) + offset % len(numeric)) % len(categories)]
        result.append(plan("bivariate", f"Average {metric} by {group}", [metric, group], "barplot"))
    if len(numeric) >= 2:
        group = next((column for column in categories if 2 <= df[column].nunique() <= 12), None)
        if group is not None:
            left, right = numeric[:2]
            result.append(plan("multivariate", f"{right} vs {left} by {group}", [left, right, group], "scatterplot"))
    if not numeric:
        for left, right in islice(combinations(categories, 2), 32):
            result.append(plan("bivariate", f"{left} by {right}", [left, right], "heatmap"))
    return result


def _compact_chart(df: pd.DataFrame, plan: dict) -> dict | None:
    columns, kind, title = plan["columns"], plan["plot_type"], plan["title"]
    column = columns[0]
    if kind == "histplot":
        chart = dynamic_chart_engine.build_histogram(df, column, title=title)
        return chart if chart["data"][0]["y"] else None
    if kind == "scatterplot":
        if len(columns) == 3:
            left, right, group = columns
            rows = df[columns].replace([np.inf, -np.inf], np.nan).dropna()
            if rows.empty:
                return None
            if len(rows) > 300:
                rows = rows.sample(300, random_state=42)
            return {
                "type": "plotly",
                "data": [
                    {"type": "scatter", "mode": "markers", "name": str(name),
                     "x": data[left].tolist(), "y": data[right].tolist()}
                    for name, data in rows.groupby(group, observed=True, sort=False)
                ],
                "layout": {"title": {"text": title}, "xaxis": {"title": left}, "yaxis": {"title": right}},
            }
        chart = dynamic_chart_engine.build_scatter(df, column, columns[1], title=title, max_points=300)
        return chart if chart["available_points"] else None
    if kind == "barplot":
        means = df.groupby(columns[1], observed=True)[column].mean().dropna()
        means = means[np.isfinite(means)].nlargest(12)
        if means.empty:
            return None
        trace = {"type": "bar", "x": list(map(str, means.index)), "y": means.tolist()}
    elif kind == "boxplot":
        values = df[column].dropna().to_numpy(dtype=float)
        values = values[np.isfinite(values)]
        if not values.size:
            return None
        q1, median, q3 = np.quantile(values, [.25, .5, .75])
        spread = q3 - q1
        inliers = values[(values >= q1 - 1.5 * spread) & (values <= q3 + 1.5 * spread)]
        trace = {
            "type": "box", "name": column, "q1": [float(q1)], "median": [float(median)],
            "q3": [float(q3)], "lowerfence": [float(inliers.min())],
            "upperfence": [float(inliers.max())], "boxpoints": False,
        }
    elif kind == "heatmap":
        other = columns[1]
        top_left = df[column].value_counts().head(8).index
        top_right = df[other].value_counts().head(8).index
        selected = df.loc[df[column].isin(top_left) & df[other].isin(top_right), columns]
        if selected.empty:
            return None
        counts = pd.crosstab(selected[column], selected[other])
        trace = {"type": "heatmap", "x": list(map(str, counts.columns)),
                 "y": list(map(str, counts.index)), "z": counts.values.tolist()}
    else:
        counts = df[column].value_counts(sort=False).nlargest(15)
        counts = counts[counts > 0]
        trace = {"type": "bar", "x": list(map(str, counts.index)), "y": counts.tolist()}
    return {"type": "plotly", "data": [trace], "layout": {"title": {"text": title}}}


def _plan_signature(plan: dict) -> tuple:
    kind = plan.get("plot_type", "histplot")
    aliases = {"histogram": "histplot", "count_plot": "countplot", "scatter": "scatterplot", "bar": "barplot"}
    return aliases.get(kind, kind), tuple(plan.get("columns") or ())


def _render_analyses(df, planned_analyses, univariate_stats, analyses_to_explain):
    for idx, plan in enumerate(planned_analyses):
        cols = plan.get("columns", [])
        p_type = plan.get("plot_type", "histplot")
        params = plan.get("parameters", {})
        a_type = plan.get("type", "univariate")
        title = plan.get("title", f"Analysis {idx+1}")
        reasoning = plan.get("reasoning", "")
        
        if idx == 0 or (idx + 1) % 8 == 0:
            yield {"type": "progress", "message": f"Generating visualization {idx+1}/{len(planned_analyses)}: {title}..."}
        
        # Verify columns exist in dataframe
        cols = [c for c in cols if c in df.columns]
        if not cols:
            continue

        # Guard: block countplot/barplot for high-cardinality columns in univariate analyses.
        # A count/bar chart with >50 categories is unreadable and provides no analytical value.
        if (
            a_type == "univariate"
            and len(cols) == 1
            and not plan.get("compact")
            and p_type in ("countplot", "barplot")
            and int(df[cols[0]].nunique(dropna=True)) > 45
        ):
            logger.warning(
                f"Skipping {p_type} for '{cols[0]}' — {int(df[cols[0]].nunique())} unique values "
                f"exceeds the 50-category readability limit."
            )
            continue

        # Generate Seaborn/Matplotlib base64 chart
        if plan.get("compact"):
            try:
                chart = _compact_chart(df, plan)
            except (ValueError, TypeError, ArithmeticError):
                chart = None
        else:
            chart = visualization.generate_custom_plot(df, cols, p_type, params)
        if not chart:
            continue

            
        # Compute summary stats for this analysis to help the AI explain it
        stats = {}
        try:
            if len(cols) == 1:
                col = cols[0]
                if col not in univariate_stats:
                    compute = _numeric_stats if pd.api.types.is_numeric_dtype(df[col]) else _categorical_stats
                    univariate_stats[col] = compute(df[col])
                stats = univariate_stats[col]
            elif len(cols) == 2:
                col1, col2 = cols[0], cols[1]
                if pd.api.types.is_numeric_dtype(df[col1]) and pd.api.types.is_numeric_dtype(df[col2]):
                    stats = {"correlation": round(float(df[col1].corr(df[col2])), 4)}
                elif pd.api.types.is_numeric_dtype(df[col1]) or pd.api.types.is_numeric_dtype(df[col2]):
                    num_col = col1 if pd.api.types.is_numeric_dtype(df[col1]) else col2
                    cat_col = col2 if num_col == col1 else col1
                    if plan.get("compact") and p_type == "barplot":
                        trace = chart["data"][0]
                        stats = {"group_means": dict(zip(trace["x"], trace["y"]))}
                    else:
                        stats = {"group_means": df.groupby(cat_col)[num_col].mean().round(4).to_dict()}
                elif plan.get("compact"):
                    trace = chart["data"][0]
                    stats = {"categories": trace["x"], "counts": dict(zip(trace["y"], trace["z"]))}
                else:
                    s = df.groupby(col1)[col2].value_counts().head(10)
                    contingency_table = {}
                    for k, count in s.items():
                        if isinstance(k, tuple) and len(k) == 2:
                            k1, k2 = str(k[0]), str(k[1])
                            if k1 not in contingency_table:
                                contingency_table[k1] = {}
                            contingency_table[k1][k2] = int(count)
                        else:
                            contingency_table[str(k)] = int(count)
                    stats = {"contingency_table": contingency_table}
            else:
                # Multivariate stats
                numeric_df = df[cols].select_dtypes(include="number")
                if numeric_df.shape[1] >= 2:
                    stats = {"correlations": numeric_df.corr().round(4).to_dict()}
                else:
                    stats = {"unique_value_counts": {c: int(df[c].nunique()) for c in cols}}
        except Exception as ex:
            logger.warning(f"Error computing stats for columns {cols}: {ex}")
            stats = {"error": str(ex)}
            
        analysis_data = {
            "title": title,
            "type": a_type,
            "columns": cols,
            "plot_type": p_type,
            "reasoning": reasoning,
            "statistics": stats,
            "chart": chart,
            "compact": bool(plan.get("compact")),
        }
        
        analyses_to_explain.append(analysis_data)


def _assemble_charts(df, summary, correlation_chart, analyses_to_explain):
    numerical_results = []
    categorical_results = []
    custom_analyses_results = []
    chart_results = []
    for analysis in analyses_to_explain:
        
        # Determine if this goes into standard univariate sections or new custom sections
        if analysis["type"] == "univariate" and len(analysis["columns"]) == 1:
            col = analysis["columns"][0]
            col_stats = ColumnStats(
                name=col,
                dtype=str(df[col].dtype),
                stats=analysis["statistics"],
                chart=analysis["chart"],
                ai_insight=None
            )
            if pd.api.types.is_numeric_dtype(df[col]):
                numerical_results.append(col_stats)
                chart_results.append(col_stats)
            else:
                categorical_results.append(col_stats)
                chart_results.append(col_stats)
        else:
            # Bivariate or Multivariate or multi-column Univariate
            result = CustomAnalysis(
                title=analysis["title"],
                type=analysis["type"],
                columns=analysis["columns"],
                plot_type=analysis["plot_type"],
                chart=analysis["chart"],
                ai_insight=None,
                reasoning=analysis["reasoning"]
            )
            custom_analyses_results.append(result)
            chart_results.append(result)

    response = EDAResponse(
        dataset_id="",  # filled in by router
        summary=summary,
        numerical_columns=numerical_results,
        categorical_columns=categorical_results,
        correlation=correlation_chart,
        custom_analyses=custom_analyses_results,
    )
    return response, chart_results


def run_full_eda_generator(
    df: pd.DataFrame, generate_ai_insights: bool = True, *, progressive: bool = False
):
    yield {"type": "progress", "message": "Computing dataset totals…"}
    summary = _dataset_summary(df)
    quick_distributions = []
    if progressive:
        yield {"type": "overview", "data": summary}
        quick_distributions = _quick_distributions(df)
        yield {"type": "distributions", "data": quick_distributions}

    df = _prepare_df_for_eda(df)
    baseline = _default_analysis_plan(df)
    analyses_to_explain = []
    univariate_stats = {}
    yield from _render_analyses(df, baseline, univariate_stats, analyses_to_explain)

    correlation_chart = None
    corr = None
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] >= 2:
        yield {"type": "progress", "message": "Computing the correlation heatmap…"}
        corr = numeric.corr()
        correlation_chart = visualization.plot_correlation(corr)

    response, chart_results = _assemble_charts(df, summary, correlation_chart, analyses_to_explain)
    if progressive and generate_ai_insights:
        yield {"type": "results", "data": {**response.model_dump(), "quick_distributions": quick_distributions}}

    if generate_ai_insights:
        yield {"type": "progress", "message": "Checking for additional AI charts..."}
        covered = {_plan_signature(plan) for plan in baseline}
        try:
            plan_response = insights.plan_eda_analyses(_analysis_metadata(df, summary))
            extra_plans = [
                plan for plan in (plan_response.get("analyses") or [])
                if isinstance(plan, dict)
                and isinstance(plan.get("plot_type", "histplot"), str)
                and isinstance(plan.get("columns"), list)
                and all(isinstance(column, str) for column in plan["columns"])
                and _plan_signature(plan) not in covered
            ]
        except Exception as error:
            logger.warning(f"Additional AI charts unavailable: {error}")
            extra_plans = []
        initial_count = len(analyses_to_explain)
        yield from _render_analyses(df, extra_plans, univariate_stats, analyses_to_explain)
        if len(analyses_to_explain) > initial_count:
            response, chart_results = _assemble_charts(df, summary, correlation_chart, analyses_to_explain)
            if progressive:
                yield {"type": "results", "data": {**response.model_dump(), "quick_distributions": quick_distributions}}

    if generate_ai_insights:
        selected = [i for i, analysis in enumerate(analyses_to_explain) if not analysis["compact"]]
        selected.extend(islice((i for i, analysis in enumerate(analyses_to_explain) if analysis["compact"]), max(0, 8 - len(selected))))
        analyses_meta = [
            {key: value for key, value in analyses_to_explain[i].items() if key not in {"chart", "compact"}}
            for i in selected
        ]
        has_correlation_insight = False
        if corr is not None:
            values = corr.to_numpy()
            columns = corr.columns.tolist()
            pairs = (
                (a, columns[j], round(float(values[i, j]), 3))
                for i, a in enumerate(columns)
                for j in range(i + 1, len(columns))
                if abs(values[i, j]) > 0.3
            )
            top_pairs = nlargest(5, pairs, key=lambda pair: abs(pair[2]))
            if top_pairs:
                has_correlation_insight = True
                analyses_meta.append({
                    "title": "Pearson correlation heatmap",
                    "type": "multivariate",
                    "columns": list(dict.fromkeys(column for a, b, _ in top_pairs for column in (a, b))),
                    "plot_type": "heatmap",
                    "reasoning": "Explain the strongest relationships without inferring causation.",
                    "statistics": {"strongest_pairs": top_pairs},
                })
            else:
                response.correlation_insight = "No numerical pair has an absolute Pearson correlation above 0.3."

        if analyses_meta:
            yield {"type": "progress", "message": "Writing AI insights…"}
            try:
                explanations = insights.explain_custom_analyses_batch(analyses_meta).get("insights")
                if isinstance(explanations, list):
                    for index, explanation in zip(selected, explanations):
                        if isinstance(explanation, str):
                            chart_results[index].ai_insight = explanation
                    if has_correlation_insight and len(explanations) == len(analyses_meta):
                        explanation = explanations[-1]
                        if isinstance(explanation, str):
                            response.correlation_insight = explanation
            except Exception as error:
                logger.warning(f"Failed to generate chart insights: {error}")

    result = response.model_dump()
    if progressive:
        result["quick_distributions"] = quick_distributions
    yield {"type": "complete", "data": result}
