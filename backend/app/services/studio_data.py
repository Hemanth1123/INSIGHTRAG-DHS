"""Read-only selection and aggregation for the manual visualization workspace."""
from collections import OrderedDict
from threading import Lock
from time import monotonic

import json
import re
import numpy as np
import pandas as pd

from app.services import dataset_store, workspace_store
from app.services.workspace_identity import authorize
from app.models.studio import StudioQuery, StudioSource

_source_cache = OrderedDict()
_profile_cache = OrderedDict()
_source_lock = Lock()
_MIB = 1024 * 1024
_SOURCE_BYTES = 128 * _MIB
_NUMERIC_AGGS = {"sum", "mean", "min", "max", "median", "std", "var", "percentile", "percent_total", "running_total", "cumulative_average"}


def clean(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, dict):
        return {str(key): clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [clean(item) for item in value]
    if isinstance(value, np.generic):
        return clean(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def authorize_sources(source: StudioSource, owner: str):
    ids = dict.fromkeys([source.dataset_id, *(join.right_id for join in source.joins)])
    return {dataset_id: authorize(dataset_id, owner) for dataset_id in ids}


def source_frame(source: StudioSource, owner: str, metadata=None):
    from app.routers.upload import merge_tables

    if metadata is None:
        metadata = authorize_sources(source, owner)
    key = workspace_store.digest(owner, source.model_dump_json())
    now = monotonic()
    with _source_lock:
        cached = _source_cache.get(key)
        if cached and cached[0] > now:
            _source_cache.move_to_end(key)
            return cached[2], metadata
    frame = dataset_store.load_dataframe(source.dataset_id)
    for join in source.joins:
        right = dataset_store.load_dataframe(join.right_id)
        if join.right_key not in right or join.left_key not in frame:
            raise ValueError("Choose an existing field on both sides of each join.")
        repeated_matches = right.loc[right[join.right_key].isin(frame[join.left_key]), join.right_key].dropna().duplicated().any()
        if repeated_matches and not source.allow_expansion:
            raise ValueError("Matching keys repeat on the right side. Use unique keys or explicitly allow row expansion.")
        if repeated_matches and len(frame) + len(right) > 1_000_000:
            raise ValueError("This join could exceed the one-million-row expansion limit.")
        frame = merge_tables(frame, right, join)
    frame.index = pd.RangeIndex(1, len(frame) + 1)
    size = int(frame.memory_usage(deep=True).sum())
    if size <= _SOURCE_BYTES:
        with _source_lock:
            _source_cache[key] = (now + 60, size, frame)
            _source_cache.move_to_end(key)
            while len(_source_cache) > 8 or sum(entry[1] for entry in _source_cache.values()) > _SOURCE_BYTES:
                _source_cache.popitem(last=False)
    return frame, metadata


def field_profiles(df):
    profiles = []
    sample = df if len(df) <= 10000 else df.sample(10000, random_state=42)
    for column in df.columns:
        values = sample[column].dropna()
        name = str(column).lower().replace(" ", "_")
        distinct = int(values.nunique())
        if pd.api.types.is_bool_dtype(values.dtype):
            kind = "boolean"
        elif pd.api.types.is_datetime64_any_dtype(values.dtype):
            kind = "datetime"
        elif pd.api.types.is_numeric_dtype(values.dtype) and not pd.api.types.is_complex_dtype(values.dtype):
            kind = "numeric"
        elif distinct <= min(50, max(8, len(values) // 4)):
            kind = "categorical"
        else:
            kind = "text"
        geo = "latitude" if name in {"latitude", "lat"} else "longitude" if name in {"longitude", "lon", "lng"} else (
            "location" if name in {"country", "iso3", "country_code", "location", "country_iso3"} else None
        )
        profiles.append({"name": column, "dtype": str(df[column].dtype), "kind": kind, "geo": geo, "distinct": distinct,
                         "profile_rows": len(sample), "examples": [str(value) for value in values.drop_duplicates().head(12)]})
    return profiles


def source_relationships(df, profiles):
    numeric = [item["name"] for item in profiles if item["kind"] == "numeric" and item["distinct"] > 1][:24]
    sample = df if len(df) <= 2048 else df.sample(2048, random_state=42)
    if len(numeric) < 2:
        return []
    correlations = sample[numeric].replace([np.inf, -np.inf], np.nan).corr(min_periods=8)
    return [
        {"x": left, "y": right, "r": round(float(correlations.at[left, right]), 3), "sample_rows": len(sample)}
        for index, left in enumerate(numeric) for right in numeric[index + 1:]
        if abs(correlations.at[left, right]) >= .35
    ]


def validate_columns(frame, columns):
    missing = [column for column in columns if column not in frame]
    if missing:
        raise ValueError("Unknown fields: " + ", ".join(missing))


def typed_value(series, value, *, upper=False):
    if pd.api.types.is_bool_dtype(series.dtype):
        values = {"true": True, "false": False, "1": True, "0": False}
        if value.casefold() not in values:
            raise ValueError("Boolean filters require true or false.")
        return values[value.casefold()]
    if pd.api.types.is_numeric_dtype(series.dtype):
        numeric = pd.to_numeric(value, errors="raise")
        if not np.isfinite(numeric):
            raise ValueError("Enter a finite numeric filter value.")
        return numeric
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        if not re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[T ])", value):
            raise ValueError("Date filters require an ISO date or timestamp.")
        date = pd.Timestamp(value)
        if series.dt.tz is not None:
            date = date.tz_localize(series.dt.tz) if date.tzinfo is None else date.tz_convert(series.dt.tz)
        elif date.tzinfo is not None:
            date = date.tz_convert("UTC").tz_localize(None)
        if upper and len(value.strip()) == 10:
            date += pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)
        return date
    return value.casefold()


def filter_mask(series, rule):
    op = rule.op
    if op in {"missing", "present"}:
        return series.isna() if op == "missing" else series.notna()
    if op in {"contains", "not_contains"}:
        hit = series.astype("string").str.contains(rule.value, case=False, regex=False, na=False)
        return hit if op == "contains" else ~hit & series.notna()
    if op == "exact":
        value = typed_value(series, rule.value) if (
            pd.api.types.is_numeric_dtype(series.dtype) or pd.api.types.is_datetime64_any_dtype(series.dtype)
        ) else rule.value
        return series.eq(value).fillna(False) & series.notna()
    typed = (pd.api.types.is_numeric_dtype(series.dtype) or pd.api.types.is_datetime64_any_dtype(series.dtype))
    comparison = series if typed else series.astype("string").str.casefold()
    if op == "in":
        return comparison.isin([typed_value(series, value) for value in rule.values])
    start = typed_value(series, rule.value)
    if op == "between":
        end = typed_value(series, rule.end, upper=True)
        if start > end:
            raise ValueError("Range start must be less than or equal to its end.")
        return comparison.between(start, end).fillna(False)
    return getattr(comparison, op)(start).fillna(False) & series.notna()


def selection_frames(df, query: StudioQuery):
    fields = query.fields.columns()
    rule_sets = [query.filters, query.dashboard_filters, query.cross_filters]
    selector = query.selection
    validate_columns(df, fields + [rule.column for rules in rule_sets for rule in rules] + ([selector.order_by] if selector.order_by else []))
    mask = None
    for rules in rule_sets:
        group = None
        for rule in rules:
            test = filter_mask(df[rule.column], rule)
            group = test if group is None else group | test if rule.logic == "or" else group & test
        if group is not None:
            mask = group if mask is None else mask & group
    filtered = df if mask is None else df.loc[mask]
    if query.search.strip():
        matching = pd.Series(False, index=filtered.index)
        for column in filtered:
            matching |= filtered[column].astype("string").str.contains(query.search.strip(), regex=False, case=False, na=False)
        filtered = filtered.loc[matching]
    if selector.deduplicate:
        filtered = filtered.drop_duplicates()
    if selector.missing == "drop" and fields:
        filtered = filtered.dropna(subset=fields)

    selected = filtered
    if selector.mode == "checked":
        selected = selected.loc[selected.index.isin(selector.checked)]
    elif selector.mode == "range":
        if selector.first > selector.last:
            raise ValueError("The first row must precede the last row.")
        selected = selected.loc[(selected.index >= selector.first) & (selected.index <= selector.last)]
    if selector.excluded:
        selected = selected.loc[~selected.index.isin(selector.excluded)]
    if selector.mode == "sample":
        selected = selected.sample(min(selector.n, len(selected)), random_state=selector.seed)
    elif selector.mode in {"top", "bottom"}:
        if selector.order_by:
            selected = selected.sort_values(selector.order_by, ascending=selector.mode == "bottom", kind="stable").head(selector.n)
        else:
            selected = selected.head(selector.n) if selector.mode == "top" else selected.tail(selector.n)
    if selector.missing == "zero":
        numeric = selected[fields].select_dtypes(include="number").columns.tolist()
        if numeric:
            selected = selected.copy()
            selected[numeric] = selected[numeric].fillna(0)
    return filtered, selected


def _aggregate(series, measure):
    operation = measure.aggregate
    if operation == "count":
        return series.count()
    if operation == "nunique":
        return series.nunique()
    if operation == "percentile":
        return series.quantile(measure.percentile / 100)
    if operation == "sum" or operation in {"percent_total", "running_total"}:
        return series.sum(min_count=1)
    return series.agg("mean" if operation == "cumulative_average" else operation)


def grouped_data(frame, dimensions, measures, top_groups=None):
    dimensions = list(dict.fromkeys(dimensions))
    values = []
    labels = set(dimensions)
    for index, metric in enumerate(measures):
        source = frame[metric.column]
        if metric.aggregate in _NUMERIC_AGGS and not pd.api.types.is_numeric_dtype(source):
            raise ValueError(f"{metric.aggregate} requires numeric values in {metric.column}.")
        label = f"{metric.aggregate}({metric.column})" if metric.aggregate != "none" else metric.column
        while label in labels:
            label = f"{label} [{index + 1}]"
        labels.add(label)
        values.append((label, metric))

    activated = [metric.aggregate != "none" for _, metric in values]
    if any(activated) and not all(activated):
        raise ValueError("Group every displayed measure or leave every measure unaggregated.")
    if not any(activated):
        result = frame.loc[:, dimensions].copy()
        for label, metric in values:
            result[label] = frame[metric.column]
        if top_groups:
            raise ValueError("Top groups requires grouped measures.")
        return result, [label for label, _ in values]

    output = []
    for label, measure in values:
        series = frame[measure.column]
        if pd.api.types.is_numeric_dtype(series):
            series = series.replace([np.inf, -np.inf], np.nan)
        if dimensions:
            keys = [frame[column] for column in dimensions]
            series = series.groupby(keys, observed=True, dropna=False, sort=False)
        aggregated = _aggregate(series, measure)
        output.append(aggregated.rename(label) if dimensions else pd.Series([aggregated], name=label))
    result = pd.concat(output, axis=1)
    if dimensions:
        result = result.reset_index()
    for label, metric in values:
        if metric.aggregate in {"running_total", "cumulative_average"} and dimensions:
            result = result.sort_values(dimensions, kind="stable")
        if metric.aggregate == "running_total":
            result[label] = result.groupby(dimensions[1:], dropna=False, observed=True)[label].cumsum() if len(dimensions) > 1 else result[label].cumsum()
        elif metric.aggregate == "cumulative_average":
            if len(dimensions) > 1:
                result[label] = result.groupby(dimensions[1:], dropna=False, observed=True)[label].transform(lambda values: values.expanding().mean())
            else:
                result[label] = result[label].expanding().mean()
        elif metric.aggregate == "percent_total":
            total = result[label].sum()
            result[label] = result[label] / total * 100 if total else np.nan
    if top_groups:
        result = result.sort_values(values[0][0], ascending=False, kind="stable").head(top_groups)
    return result, [label for label, _ in values]


def as_records(frame):
    return json.loads(frame.to_json(orient="records", date_format="iso", double_precision=15))

def profiles_for(df):
    from weakref import ref
    key = id(df)
    with _source_lock:
        current = _profile_cache.get(key)
        if current and current[0]() is df:
            _profile_cache.move_to_end(key)
            return current[1]
    profiles = field_profiles(df)
    summary = (profiles, source_relationships(df, profiles))
    with _source_lock:
        _profile_cache[key] = (ref(df), summary)
        _profile_cache.move_to_end(key)
        while len(_profile_cache) > 16:
            _profile_cache.popitem(last=False)
    return summary
