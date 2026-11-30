"""Compile supported analytical language into explicit, inspectable Pandas operations."""

import math
import json
import re
from decimal import Decimal, InvalidOperation

import numpy as np
import pandas as pd

from app.services import dynamic_chart_engine

_AGGS = {
    "sum": "sum", "total": "sum", "average": "mean", "mean": "mean",
    "median": "median", "minimum": "min", "maximum": "max", "min": "min", "max": "max",
    "count": "count", "distinct count": "nunique", "unique count": "nunique",
}
_AGG = "|".join(sorted(_AGGS, key=len, reverse=True))
_ANALYTICAL = re.compile(
    rf"\b({_AGG}|how many|highest|lowest|correlation|compare|distribution|plot|chart|top|bottom|standard deviation|variance|percentage|percent|ratio|weighted|growth|forecast|calculate|compute)\b",
    re.I,
)
_FOLLOWUP = re.compile(r"^(?:and\b|what about\b|how about\b|how does it compare\b|compare it\b|same\b|(?:plot|chart|show) (?:it|that)\b)", re.I)


class AmbiguousOperation(ValueError):
    pass


class UnknownColumn(AmbiguousOperation):
    pass


def _label(value: str) -> str:
    return re.sub(r"[_\s-]+", " ", value.strip(" `'\"")).casefold()


def column_name(text: str, columns: list[str]) -> str:
    normalized = _label(text)
    matches = [column for column in columns if _label(column) == normalized]
    if len(matches) == 1:
        return matches[0]
    if not matches and normalized == "sales revenue":
        matches = [column for column in columns if _label(column) == "revenue"]
        if len(matches) == 1:
            return matches[0]
    error = AmbiguousOperation if matches else UnknownColumn
    raise error(f"Which column should I use for “{text.strip()}”?")


def _criterion(text: str, columns: list[str]) -> dict:
    match = re.fullmatch(r"(.+?)\s*(>=|<=|!=|==|=|>|<)\s*(.+)", text)
    if not match:
        raise AmbiguousOperation("Specify the filter as a column, operator, and value, for example Region = North.")
    label, op, value = match.groups()
    if re.search(r"\s+(?:and|or)\s+", value, re.I) and not (value[0] == value[-1] and value[0] in "\"'"):
        raise AmbiguousOperation("Use one filter per clause, or quote a value containing “and” or “or”.")
    return {"column": column_name(label, columns), "op": "=" if op == "==" else op, "value": value.strip(" `'\"")}


def _criteria(text: str, columns: list[str]) -> list[dict]:
    clauses = []
    start = 0
    for match in re.finditer(r'''"[^"]*"|'[^']*'|`[^`]*`|\s+(and|or)\s+''', text, re.I):
        if not match[1]:
            continue
        if match[1].lower() == "or":
            raise AmbiguousOperation("Use AND filters for this calculation. OR filters need a different selection.")
        clauses.append(_criterion(text[start:match.start()].strip(), columns))
        start = match.end()
    return [*clauses, _criterion(text[start:].strip(), columns)]


def compile_operation(question: str, columns: list[str], working: dict | None) -> dict | None:
    text = question.strip().rstrip("?.!").strip()
    if (reuse := re.fullmatch(r"(.+?) (?:using|with|keeping) (?:the )?same filters", text, re.I)):
        if not working or not working.get("filters"):
            raise AmbiguousOperation("There are no filters in the previous calculation. Specify the filters to reuse.")
        operation = compile_operation(reuse[1], columns, working)
        if not operation or operation.get("filters") or operation["kind"] in {"overview", "missing"}:
            raise AmbiguousOperation("Specify one operation to apply with the previous filters.")
        return {**operation, "filters": working["filters"], "parent_turn": working["turn_id"]}
    if re.fullmatch(r"(?:summari[sz]e|describe|give me an overview of) (?:this|the) dataset(?: and its key characteristics)?", text, re.I):
        return {"kind": "overview"}
    if re.fullmatch(r"(?:how many (?:rows|records)(?: are (?:in (?:this|the) dataset|there))?|(?:count|number of) (?:rows|records))", text, re.I):
        return {"kind": "rows"}

    missing = re.fullmatch(r"how many missing values are in (.+)", text, re.I)
    if missing:
        return {"kind": "missing", "target": column_name(missing[1], columns)}

    if (match := re.fullmatch(r"(?:how does it compare to|compare it (?:to|with)) (.+)", text, re.I)):
        if not working or not working.get("group") or not working.get("reference"):
            raise AmbiguousOperation("Which two categories and which metric should I compare?")
        return {
            "kind": "compare", "group": working["group"], "target": working.get("target"),
            "agg": working["agg"], "categories": [working["reference"], match[1]],
            "reference_literal": True,
            "filters": working.get("filters", []), "parent_turn": working["turn_id"],
            "interpreted": working.get("interpreted", False),
            "column_alias": working.get("column_alias"), "source_inferred": working.get("source_inferred", False),
        }

    chart_previous = re.fullmatch(r"(?:plot|chart|show) (?:it|that)(?: as (?:a )?(bar|line|pie) chart)?", text, re.I)
    if chart_previous:
        if not working or working["kind"] not in {"group", "rank"}:
            raise AmbiguousOperation("Which grouped result should I plot?")
        return {**_working_operation(working), "chart": (chart_previous[1] or "bar").lower()}

    change = re.fullmatch(rf"(?:and|what about|how about) (?:the )?({_AGG})(?: instead)?", text, re.I)
    if change and working and working["kind"] in {"metric", "group", "rank", "compare"}:
        return {**_working_operation(working), "agg": _AGGS[change[1].lower()], "interpreted": False}

    follow = re.fullmatch(r"(?:and|what about|how about|same for) (?:just )?(?:for )?(.+)", text, re.I)
    if follow:
        if not working or working["kind"] not in {"metric", "group", "rank", "rows"}:
            raise AmbiguousOperation("Which previous calculation should I apply to that value?")
        operation = _working_operation(working)
        constraints = operation.get("filters", [])
        group = operation.get("group")
        if not group and constraints:
            group = constraints[-1]["column"]
        if not group:
            raise AmbiguousOperation("Which column contains the value you want to filter by?")
        value = _category_text(follow[1], group)
        filters = [item for item in constraints if item["column"] != group]
        return {
            "kind": "rows" if operation["kind"] == "rows" else "metric",
            "target": operation.get("target"), "agg": operation.get("agg"),
            "group": group, "filters": [*filters, {"column": group, "op": "=", "value": value, "known_category": True}],
            "parent_turn": working["turn_id"], "interpreted": working.get("interpreted", False),
            "column_alias": working.get("column_alias"), "source_inferred": working.get("source_inferred", False),
        }

    # Split only at an explicit WHERE clause. Other unrecognized constraints must not be ignored.
    expression, *where = re.split(r"\s+where\s+", text, maxsplit=1, flags=re.I)
    filters = _criteria(where[0], columns) if where else []

    count_groups = re.fullmatch(r"(?:how many (?:rows|records) are in each|count (?:rows|records) by) (.+?)(?: category)?", expression, re.I)
    if count_groups:
        return {"kind": "group", "group": column_name(count_groups[1], columns), "agg": "count", "filters": filters}
    if filters and re.fullmatch(r"(?:how many|count) (?:rows|records)(?: are there)?", expression, re.I):
        return {"kind": "rows", "filters": filters}
    if filters and re.fullmatch(r"(?:show|list) (?:the )?(?:rows|records)", expression, re.I):
        return {"kind": "records", "filters": filters, "limit": 25, "column_limit": 50}

    comparison = re.fullmatch(rf"compare ({_AGG}) (?:of )?(.+?) for (.+?) (?:vs\.?|versus) (.+?) by (.+)", expression, re.I)
    if comparison:
        return {
            "kind": "compare", "agg": _AGGS[comparison[1].lower()],
            "target": column_name(comparison[2], columns), "group": column_name(comparison[5], columns),
            "categories": [comparison[3], comparison[4]], "filters": filters,
        }

    rank = re.fullmatch(rf"which (.+?) has the (highest|lowest) (?:(?P<agg>{_AGG}) (?:of )?)?(.+)", expression, re.I)
    if rank:
        return {
            "kind": "rank", "group": column_name(rank[1], columns), "target": column_name(rank[4], columns),
            "agg": _AGGS[rank["agg"].lower()] if rank["agg"] else "sum",
            "descending": rank[2].lower() == "highest", "interpreted": not bool(rank["agg"]), "filters": filters,
        }

    ranking = re.fullmatch(r"(?:(?:show|list) (?:me )?(?:the )?)?(top|bottom) (\d{1,2}) (?:rows|records) (?:sorted )?by (.+)", expression, re.I)
    if ranking and 1 <= int(ranking[2]) <= 50:
        return {"kind": "top", "target": column_name(ranking[3], columns),
                "limit": int(ranking[2]), "descending": ranking[1].lower() == "top", "filters": filters}

    corr = re.fullmatch(r"(?:what is the )?(?:(pearson|spearman) )?correlation between (.+?) and (.+)", expression, re.I)
    if corr:
        return {"kind": "correlation", "target": column_name(corr[2], columns),
                "secondary": column_name(corr[3], columns), "method": (corr[1] or "pearson").lower(), "filters": filters}

    hist = re.fullmatch(r"(?:plot|show) (?:me )?(?:a |the )?(?:histogram|distribution) of (.+)", expression, re.I)
    if hist:
        return {"kind": "histogram", "target": column_name(hist[1], columns), "filters": filters}

    scatter = re.fullmatch(r"(?:plot|show) (?:a )?scatter(?: plot)? of (.+?) (?:against|vs\.?|and) (.+)", expression, re.I)
    if scatter:
        return {"kind": "scatter", "target": column_name(scatter[1], columns), "secondary": column_name(scatter[2], columns), "filters": filters}

    box = re.fullmatch(r"(?:plot|show) (?:a )?box ?plot of (.+?)(?: by (.+))?", expression, re.I)
    if box:
        return {"kind": "box", "target": column_name(box[1], columns), "group": column_name(box[2], columns) if box[2] else None, "filters": filters}

    if re.fullmatch(r"(?:plot|show) (?:a |the )?(?:correlation )?heatmap", expression, re.I):
        return {"kind": "heatmap", "filters": filters}

    chart = re.fullmatch(rf"(?:plot|chart|visuali[sz]e) (?:(?P<agg>{_AGG}) (?:of )?)?(.+?) by (.+?)(?: as a (bar|line|pie) chart)?", expression, re.I)
    if chart:
        return {"kind": "group", "target": column_name(chart[2], columns), "group": column_name(chart[3], columns),
                "agg": _AGGS[chart["agg"].lower()] if chart["agg"] else "sum",
                "chart": (chart[4] or "bar").lower(), "interpreted": not bool(chart["agg"]), "filters": filters}

    metric = re.fullmatch(rf"(?:(?:what is|show(?: me)?|calculate|compute) (?:the )?)?({_AGG}) (?:of )?(.+?)(?: (?:grouped )?by (.+))?", expression, re.I)
    if metric:
        return {
            "kind": "group" if metric[3] else "metric", "target": column_name(metric[2], columns),
            "group": column_name(metric[3], columns) if metric[3] else None,
            "agg": _AGGS[metric[1].lower()], "filters": filters,
        }
    if where or _ANALYTICAL.search(text) or _FOLLOWUP.search(text):
        raise AmbiguousOperation("I couldn't bind that calculation safely. Specify the metric, column, and any grouping or filter.")
    return None


def _working_operation(working: dict) -> dict:
    return {
        **{k: v for k, v in working.items() if k in {
            "kind", "target", "group", "agg", "filters", "descending", "interpreted", "categories",
            "column_alias", "source_inferred", "reference_literal",
        }},
        "parent_turn": working["turn_id"],
    }


def _category_text(value: str, column: str) -> str:
    value = re.sub(r"^the\s+", "", value.strip(), flags=re.I)
    if value.casefold().endswith(" " + column.casefold()):
        value = value[:-len(column)].strip()
    return value.strip(" `'\"")


def _numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series.dtype) and not (
        pd.api.types.is_bool_dtype(series.dtype) or pd.api.types.is_complex_dtype(series.dtype)
    )


def _filter(df: pd.DataFrame, filters: list[dict]) -> pd.DataFrame:
    for clause in filters:
        series = df[clause["column"]]
        value, op = clause["value"], clause["op"]
        if _numeric(series):
            try:
                number = Decimal(value)
                if not number.is_finite() or abs(number.adjusted()) > 300:
                    raise InvalidOperation
                value = int(number) if number == number.to_integral_value() else float(number)
                if isinstance(value, float) and not math.isfinite(value):
                    raise InvalidOperation
            except (InvalidOperation, OverflowError, ValueError):
                raise AmbiguousOperation(f"Use a finite numeric value for {series.name}.")
            comparable = series
        elif pd.api.types.is_datetime64_any_dtype(series.dtype):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?", value):
                raise AmbiguousOperation(f"Use an ISO date (YYYY-MM-DD) or timestamp for {series.name}.")
            try:
                value = pd.Timestamp(value)
            except ValueError:
                raise AmbiguousOperation(f"Use an unambiguous date for {series.name}.")
            comparable = series
        else:
            if op not in {"=", "!="}:
                raise AmbiguousOperation(f"For {series.name}, use = or !=.")
            comparable = series.astype("string").str.casefold()
            value = value.casefold()
        fn = {"=": "eq", "!=": "ne", ">": "gt", "<": "lt", ">=": "ge", "<=": "le"}[op]
        mask = getattr(comparable, fn)(value).fillna(False) & series.notna()
        if clause.get("known_category") and not mask.any():
            raise AmbiguousOperation(f"“{clause['value']}” was not found in {series.name} for the previous selection.")
        df = df.loc[mask]
    return df


def _value(raw):
    if isinstance(raw, np.generic):
        raw = raw.item()
    if pd.isna(raw):
        return None
    if isinstance(raw, float) and not math.isfinite(raw):
        raise AmbiguousOperation("The calculation produced a non-finite value. Check the source values.")
    return raw


def _format(value) -> str:
    if isinstance(value, float) and 0 < abs(value) < 1e-7:
        return f"{value:.8g}"
    if isinstance(value, float):
        return f"{value:,.8f}".rstrip("0").rstrip(".")
    return f"{value:,}" if isinstance(value, int) else str(value)


def _safe_sum(series: pd.Series):
    if not len(series):
        return None
    if pd.api.types.is_integer_dtype(series.dtype) and len(series):
        max_abs = max(abs(int(series.min())), abs(int(series.max())))
        if max_abs * len(series) > np.iinfo(np.int64).max:
            return sum(map(int, series))
    if pd.api.types.is_float_dtype(series.dtype):
        return math.fsum(series)
    return series.sum(min_count=1)


def _chart_from_groups(groups, group, label, chart_type):
    categories, values = list(groups), list(groups.values())
    trace = {"type": "bar", "x": categories, "y": values}
    if chart_type == "line":
        trace = {"type": "scatter", "mode": "lines+markers", "x": categories, "y": values}
    elif chart_type == "pie":
        if any(value < 0 for value in values):
            raise AmbiguousOperation("Pie charts require nonnegative values. Use a bar chart for this metric.")
        trace = {"type": "pie", "labels": categories, "values": values}
    return {
        "type": "plotly", "data": [trace],
        "layout": {**dynamic_chart_engine.DARK_LAYOUT, "xaxis": {"title": group}, "yaxis": {"title": label}},
    }


def execute_metadata(schema: dict, operation: dict) -> dict:
    rows = schema["rows"]
    metrics = {"Rows": rows}
    answer = f"**{rows:,} rows** in this dataset."
    if operation["kind"] == "overview":
        columns = schema["columns"]
        metrics["Columns"] = columns
        answer = f"This dataset has **{rows:,} rows** and **{columns:,} columns**. Columns: "
        answer += ", ".join(schema["column_names"][:20]) + "."
    return {
        "answer": answer, "numerical_results": metrics, "table": None, "chart": None,
        "rows_considered": rows, "reference": None, "query_type": "analytical",
    }


def execute(df: pd.DataFrame, operation: dict) -> dict:
    selected = _filter(df, operation.get("filters", []))
    kind = operation["kind"]
    target, group, agg = (operation.get(key) for key in ("target", "group", "agg"))
    target_series = selected[target] if target else None
    if agg and agg not in {"count", "nunique"} and (target_series is None or not _numeric(target_series)):
        raise AmbiguousOperation(f"{agg.title()} requires a numeric column. Choose a numeric field instead of {target or 'a row count'}.")
    answer = None
    metrics, table, chart, reference = {}, None, None, None
    label = f"{agg.title()} of {target}" if agg and target else "Rows"

    if kind == "overview":
        metrics = {"Rows": len(selected), "Columns": len(selected.columns)}
        answer = f"This dataset has **{len(selected):,} rows** and **{len(selected.columns):,} columns**. Columns: " + ", ".join(map(str, selected.columns[:20])) + "."
    elif kind == "rows":
        metrics = {label: len(selected)}
        answer = f"**{_format(len(selected))} rows** match this selection."
    elif kind == "missing":
        count = int(target_series.isna().sum())
        answer, metrics = f"**{count:,}** values are missing in **{target}**.", {f"Missing values in {target}": count}
    elif kind == "records":
        snippet = selected.iloc[:operation["limit"], :operation["column_limit"]]
        table = {"columns": list(snippet.columns), "rows": json.loads(snippet.to_json(orient="records", date_format="iso"))}
        answer = f"**{len(selected):,} rows** match. Showing the first **{len(snippet):,}**."
        if len(selected.columns) > len(snippet.columns):
            answer += f" The table displays the first {len(snippet.columns)} columns."
        metrics = {"Matching rows": len(selected)}
    elif kind == "metric":
        if target_series is None:
            result = len(selected)
        elif agg == "sum":
            result = _value(_safe_sum(target_series.dropna()))
        else:
            result = _value(target_series.agg(agg))
        metrics[label] = result
        answer = f"**{label}**: **{_format(result)}**." if result is not None else f"No valid values for {target} match this selection."
    elif kind in {"group", "rank", "compare"}:
        if kind == "compare":
            names = [
                value if i == 0 and operation.get("reference_literal") else _category_text(value, group)
                for i, value in enumerate(operation["categories"])
            ]
            if names[0].casefold() == names[1].casefold():
                raise AmbiguousOperation("Choose two different categories.")
            wanted = selected[group].astype("string").str.casefold().isin([name.casefold() for name in names])
            selected = selected.loc[wanted]
        grouped = selected.groupby(group, observed=True, sort=False)
        if not target:
            grouped = grouped.size()
        elif agg == "sum":
            series = selected[target].dropna()
            if pd.api.types.is_integer_dtype(series.dtype) and len(series) and max(abs(int(series.min())), abs(int(series.max()))) * len(series) > np.iinfo(np.int64).max:
                grouped = grouped[target].agg(lambda values: _safe_sum(values.dropna()))
            else:
                grouped = grouped[target].sum(min_count=1)
        else:
            grouped = grouped[target].agg(agg)
        ranked = grouped.dropna()
        if operation.get("chart") == "line" and kind == "group":
            ranked = ranked.sort_index()
        else:
            ranked = ranked.sort_values(ascending=not operation.get("descending", True), kind="stable")
        values = {str(key): _value(value) for key, value in ranked.iloc[:50].items()}
        if kind == "compare":
            resolved = {}
            for name in names:
                matching = [value for key, value in values.items() if key.casefold() == name.casefold()]
                if len(matching) != 1:
                    raise AmbiguousOperation(f"Could not identify one category named “{name}” in {group}.")
                resolved[name] = matching[0]
            values = resolved
            first, second = names
            difference = _value(values[first] - values[second])
            answer = f"**{label}**: {first} **{_format(values[first])}**, {second} **{_format(values[second])}**. Difference ({first} minus {second}): **{_format(difference)}**."
            metrics = {"Difference": difference}
        elif values:
            if kind == "rank":
                reference = next(iter(values))
                winner = values[reference]
                ties = [str(key) for key, value in ranked.items() if value == winner]
                leaders = ", ".join(ties[:5]) + (f" and {len(ties) - 5} more" if len(ties) > 5 else "")
                reference = reference if len(ties) == 1 else None
                answer = f"**{leaders}** {'leads' if len(ties) == 1 else 'tie'} at **{_format(winner)}** using {label.lower()} by {group}."
            else:
                answer = f"**{label}** by **{group}**. Showing {len(values):,} of {len(ranked):,} groups."
        value_column = label if label != group else "Computed " + label
        table = {"columns": [group, value_column], "rows": [{group: key, value_column: value} for key, value in values.items()]}
        if values and (operation.get("chart") or kind == "rank"):
            chart = _chart_from_groups(values, group, label, operation.get("chart", "bar"))
        if not values:
            answer = f"No valid results for {label.lower()} by {group}."
    elif kind == "top":
        ranked = selected.dropna(subset=[target]).sort_values(
            target, ascending=not operation["descending"], kind="stable"
        ).head(operation["limit"])
        table = {"columns": list(ranked.columns), "rows": json.loads(ranked.to_json(orient="records", date_format="iso"))}
        answer = f"Showing **{len(ranked):,} rows** sorted by **{target}** ({'highest' if operation['descending'] else 'lowest'} first)."
    elif kind in {"correlation", "scatter"}:
        secondary = operation["secondary"]
        if target == secondary or not all(_numeric(selected[column]) for column in (target, secondary)):
            raise AmbiguousOperation("Choose two distinct numeric columns.")
        if kind == "correlation":
            pairs = selected[[target, secondary]].replace([np.inf, -np.inf], np.nan).dropna()
            method = operation["method"]
            if method == "spearman":
                pairs = pairs.rank()
            value = _value(pairs[target].corr(pairs[secondary])) if len(pairs) >= 2 else None
            metrics = {operation["method"].title() + " correlation": value}
            answer = f"**{operation['method'].title()} correlation** between {target} and {secondary}: **{_format(value)}** across {len(pairs):,} complete pairs." if value is not None else "Correlation is undefined with these data."
        else:
            chart = dynamic_chart_engine.build_scatter(selected, target, secondary)
            answer = f"Scatter plot of **{target}** and **{secondary}**."
            plotted = len(chart["data"][0]["x"])
            if plotted < chart["available_points"]:
                answer += f" Showing a reproducible sample of {plotted:,} of {chart['available_points']:,} complete pairs."
    elif kind in {"histogram", "box"}:
        if not _numeric(target_series):
            raise AmbiguousOperation(f"{kind.title()} requires a numeric column.")
        chart = dynamic_chart_engine.build_histogram(selected, target) if kind == "histogram" else dynamic_chart_engine.build_boxplot(selected, target, group)
        answer = f"**{kind.title()}** for **{target}**."
    elif kind == "heatmap":
        count = len(selected.select_dtypes(include="number").columns)
        if count < 2:
            raise AmbiguousOperation("A correlation heatmap requires two or more numeric columns.")
        chart = dynamic_chart_engine.build_heatmap(selected)
        answer = f"Pearson correlation heatmap for the first {min(count, 15)} of {count} numeric columns."
    if operation.get("interpreted"):
        answer += " I used sum to aggregate the metric within each group."
    if operation.get("filters"):
        criteria = ", ".join(f"{item['column']} {item['op']} {item['value']}" for item in operation["filters"])
        answer += f" Filters: {criteria}."
    return {
        "answer": answer, "numerical_results": metrics or None, "table": table, "chart": chart,
        "rows_considered": len(selected), "reference": reference,
        "query_type": "visualization" if operation.get("chart") or kind in {"histogram", "scatter", "box", "heatmap"} else "analytical",
    }
