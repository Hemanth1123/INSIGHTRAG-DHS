"""Deterministic chart catalog, typed bindings, and analytical trace builders."""
from itertools import combinations
from statistics import NormalDist

import numpy as np
import pandas as pd

from app.services.studio_data import as_records, clean, grouped_data

CATALOG = {}


def _family(family, requirements, definitions):
    for key, name, why in definitions:
        CATALOG[key] = {"id": key, "label": name, "family": family, "requires": requirements, "why": why}


_family("Comparison", {"x": "any", "y": "measure"}, [
    ("bar", "Bar", "Compare values across categories."),
    ("horizontal_bar", "Horizontal bar", "Compare values with long category labels."),
    ("grouped_bar", "Grouped bar", "Compare several measures side by side."),
    ("stacked_bar", "Stacked bar", "Compare totals and their components."),
    ("normalized_bar", "100% stacked bar", "Compare category composition on the same percentage scale."),
    ("line", "Line", "Follow changes along an ordered field."),
    ("step_line", "Step line", "Show changes that occur at discrete boundaries."),
    ("smooth_line", "Smooth line", "Follow an ordered series with interpolated curves."),
    ("area", "Area", "Emphasize the size of a series over its baseline."),
    ("lollipop", "Lollipop", "Compare values with a compact zero baseline."),
    ("dot", "Category dot plot", "Compare category values without filled bars."),
    ("waterfall", "Waterfall", "Show how individual changes accumulate."),
    ("funnel", "Funnel", "Compare magnitudes across sequential stages."),
    ("radar", "Radar", "Compare profiles across shared dimensions."),
    ("pareto", "Pareto", "Show the largest contributors and cumulative percentage."),
    ("treemap", "Treemap", "Compare nonnegative part-to-whole values with sized tiles."),
    ("sunburst", "Sunburst", "Show part-to-whole values in a radial hierarchy."),
])
_family("Composition", {"x": "any", "y": "measure"}, [
    ("pie", "Pie", "Display nonnegative components of a positive total."),
    ("donut", "Donut", "Compare components with a clear central opening."),
])
_family("Distribution", {"y": "numeric"}, [
    ("histogram", "Histogram", "Count selected observations in numeric bins."),
    ("probability_histogram", "Probability histogram", "Compare shares across numeric bins."),
    ("cumulative_histogram", "Cumulative histogram", "Show accumulated counts across numeric bins."),
    ("box", "Box plot", "Compare medians, quartiles, and spread."),
    ("violin", "Violin", "Compare the shape of numeric distributions."),
    ("density", "Density", "Estimate the shape of a continuous distribution."),
    ("ecdf", "Empirical CDF", "Show the share of observations at or below each value."),
    ("qq", "Normal Q–Q", "Compare observed quantiles with a normal reference."),
    ("rug", "Rug", "Show each observation along a numeric scale."),
    ("strip", "Strip", "Show individual observations with reproducible jitter."),
    ("swarm", "Swarm", "Separate nearby observations vertically to reveal overlap."),
])
_family("Distribution", {"x": "any", "y": "numeric", "z": "numeric"}, [
    ("error_bar", "Error bars", "Display a numeric estimate with supplied symmetric error."),
    ("range_bar", "Range bar", "Display a supplied low value and high value."),
])
_family("Relationships", {"x": "numeric", "y": "numeric"}, [
    ("scatter", "Scatter", "Inspect association between two numeric variables."),
    ("regression", "Linear regression", "Compare observations with a least-squares fit."),
    ("hexbin", "Hexbin", "Count dense paired observations in staggered hexagonal bins."),
    ("contour", "Density contour", "Show density regions for paired observations."),
    ("joint", "Joint plot", "Combine scatter and marginal distributions."),
    ("cluster", "Cluster assignments", "Plot numeric pairs with supplied cluster labels."),
    ("residual", "Residuals", "Compare predictions with their actual-minus-predicted errors."),
])
_family("Relationships", {"x": "numeric", "y": "numeric", "size": "numeric"}, [
    ("bubble", "Bubble", "Encode a third numeric field as marker size."),
])
_family("Relationships", {"y": "numeric_many"}, [
    ("correlation", "Correlation heatmap", "Compare Pearson correlation coefficients across measures."),
    ("pair", "Pair plot", "Inspect pairwise distributions across several measures."),
    ("parallel", "Parallel coordinates", "Compare multivariate numeric profiles row by row."),
])
_family("Time series", {"x": "datetime", "y": "numeric"}, [
    ("multiline", "Multi-line", "Compare measures or groups along a time axis."),
    ("stacked_area", "Stacked area", "Show components and combined magnitude over time."),
    ("streamgraph", "Streamgraph", "Show centered stacked components over time."),
    ("moving_average", "Moving average", "Smooth a time series using a configurable observation window."),
    ("forecast", "Linear trend forecast", "Project a fitted trend using the observed date spacing."),
    ("calendar", "Calendar heatmap", "Compare values by day and calendar week."),
    ("seasonal", "Seasonal decomposition", "Separate an observed series into trend, seasonal, and residual parts."),
])
_family("Time series", {"x": "datetime", "open": "numeric", "high": "numeric", "low": "numeric", "close": "numeric"}, [
    ("candlestick", "Candlestick", "Display supplied open, high, low, and close observations."),
    ("ohlc", "OHLC", "Display open, high, low, and close as price ticks."),
])
_family("Time series", {"x": "datetime", "target": "datetime"}, [
    ("gantt", "Gantt", "Visualize start and finish timestamps for tasks."),
])
_family("Business", {"y": "numeric"}, [
    ("gauge", "Gauge", "Compare a single value with a defined benchmark."),
    ("bullet", "Bullet", "Compare a single value and benchmark on a compact scale."),
])
_family("Business", {"x": "any", "target": "any", "y": "measure"}, [
    ("sankey", "Sankey", "Explore measured flow from sources to destinations."),
])
_family("Business", {"x": "any", "target": "any"}, [
    ("network", "Network graph", "Display relationships between source and destination identifiers."),
    ("chord", "Chord diagram", "Compare links around a circular node layout."),
])
_family("Geography", {"latitude": "numeric", "longitude": "numeric"}, [
    ("geo_point", "Point distribution map", "Map observed latitude and longitude locations."),
    ("geo_heat", "Geographical heatmap", "Count observed locations in geographic grid cells."),
])
_family("Geography", {"latitude": "numeric", "longitude": "numeric", "size": "numeric"}, [
    ("geo_bubble", "Geographical bubble map", "Size plotted coordinates by a supplied measure."),
])
_family("Geography", {"location": "any", "y": "measure"}, [
    ("choropleth", "Choropleth", "Color countries using ISO-3 codes or country names."),
])
_family("Geography", {"latitude": "numeric", "longitude": "numeric", "x": "numeric", "z": "numeric"}, [
    ("geo_flow", "Geographical flow map", "Connect latitude and longitude pairs to destination coordinates."),
])
_family("Model diagnostics", {"x": "any", "target": "any"}, [
    ("confusion", "Confusion matrix", "Compare supplied actual and predicted class labels."),
])
_family("Model diagnostics", {"x": "any", "y": "numeric"}, [
    ("roc", "ROC curve", "Evaluate supplied binary labels and positive-class scores."),
    ("precision_recall", "Precision–recall", "Evaluate precision and recall from supplied labels and scores."),
    ("importance", "Feature importance", "Rank supplied feature-importance values."),
    ("shap", "SHAP summary", "Summarize supplied SHAP values by feature."),
])
_family("Model diagnostics", {"x": "numeric", "y": "numeric"}, [
    ("learning", "Learning curve", "Plot supplied training sizes or iterations and measured scores."),
])
_family("Advanced", {"x": "numeric", "y": "numeric", "z": "numeric"}, [
    ("scatter3d", "3D scatter", "Inspect relationships across three numeric fields."),
    ("surface3d", "3D surface", "Plot a measured height at distinct grid coordinates."),
    ("bar3d", "3D bar", "Display measured heights as vertical bars on a grid."),
])
_family("Advanced", {"x": "numeric", "y": "numeric", "size": "numeric", "frame": "any"}, [
    ("animated_bubble", "Animated bubble", "Compare observed bubble positions across frames."),
])

_CART = set("bar horizontal_bar grouped_bar stacked_bar normalized_bar line step_line smooth_line area lollipop dot pie donut waterfall funnel radar pareto treemap sunburst multiline stacked_area streamgraph importance learning".split())
_DIST = set("histogram probability_histogram cumulative_histogram box violin density ecdf qq rug strip swarm error_bar range_bar shap".split())
_PAIR = set("scatter bubble regression hexbin contour joint cluster residual animated_bubble".split())
_GEO = set("geo_point geo_heat geo_bubble choropleth geo_flow".split())
_TIME = set("moving_average forecast calendar seasonal candlestick ohlc gantt".split())
_AGGREGATED = _CART | {"gauge", "bullet", "choropleth", "sankey", "moving_average", "forecast", "calendar", "seasonal"}
_SINGLE_Y = _PAIR | _GEO | _TIME | (_DIST - {"error_bar", "range_bar"}) | {
    "pie", "donut", "pareto", "waterfall", "funnel", "treemap", "sunburst", "error_bar", "range_bar",
    "roc", "precision_recall", "scatter3d", "surface3d", "bar3d",
}
_ORIENTABLE = {"bar", "horizontal_bar", "grouped_bar", "stacked_bar", "normalized_bar"}
for key, item in CATALOG.items():
    item.update(aggregates=key in _AGGREGATED, max_y=1 if key in _SINGLE_Y else None,
                secondary=key in _CART and key not in _SINGLE_Y, orientation=key in _ORIENTABLE)
_FULL = set("waterfall funnel radar treemap sunburst parallel sankey gauge bullet candlestick ohlc scatter3d surface3d bar3d animated_bubble".split()) | _GEO
_COLOR = ["#9180fa", "#52bbd4", "#e08bbd", "#87ba79", "#f0a772"]


def reasons(spec, profiles, chart):
    fields = spec.fields
    types = {item["name"]: item["kind"] for item in profiles}
    roles = CATALOG[chart]["requires"]
    errors = []
    if CATALOG[chart]["max_y"] == 1 and len(fields.y + fields.secondary) > 1:
        errors.append("Choose one Y measure for this chart.")
    if chart not in _AGGREGATED and any(measure.aggregate != "none" for measure in fields.y + fields.secondary):
        errors.append("Choose No aggregation for charts that require individual observations.")
    if fields.secondary and not CATALOG[chart]["secondary"]:
        errors.append("Secondary Y measures require a comparison chart.")

    if chart == "cluster":
        roles = {**roles, "legend": "any"}
    for role, expected in roles.items():
        if role == "y":
            values = fields.y + fields.secondary
            if len(values) < (2 if expected == "numeric_many" else 1):
                errors.append("Assign " + ("at least two Y measures." if expected == "numeric_many" else "a Y measure."))
            elif expected.startswith("numeric") and any(types.get(value.column) != "numeric" for value in values):
                errors.append("Y measures must be numeric.")
            elif expected == "measure" and any(types.get(value.column) != "numeric" and value.aggregate not in {"count", "nunique"} for value in values):
                errors.append("Non-numeric Y fields require Count or Distinct count.")
        else:
            column = getattr(fields, role)
            if not column:
                errors.append(f"Assign {role.replace('_', ' ')}.")
            elif expected != "any" and types.get(column) != expected:
                errors.append(f"{role.replace('_', ' ').title()} must be {expected}.")
    if chart in {"gauge", "bullet"} and spec.benchmark is None:
        errors.append("Enter a benchmark.")
    if (fields.facet_row or fields.facet_col) and chart not in (_CART - {"pie", "donut", "radar", "treemap", "sunburst", "funnel", "waterfall", "pareto"}) | {"scatter", "bubble", "regression", "box", "violin", "histogram"}:
        errors.append("This chart does not support facets.")
    return errors


def _sample(frame, maximum):
    return frame if len(frame) <= maximum else frame.sample(maximum, random_state=42).sort_index()


def _finite(frame, names):
    return frame.loc[:, list(dict.fromkeys(names))].replace([np.inf, -np.inf], np.nan).dropna(subset=list(dict.fromkeys(names)))


def _scatter(x, y, *, mode="markers", **options):
    return {"type": "scatter", "mode": mode, "x": list(x), "y": list(y), **options}


def _dimensions(fields):
    return list(dict.fromkeys(field for field in [fields.x, fields.legend, fields.group, fields.color, fields.facet_row, fields.facet_col] if field))


def _series(frame, fields, labels):
    dimensions = list(dict.fromkeys(value for value in [fields.legend, fields.color, fields.group] if value and value != fields.x))
    groups = frame.groupby(dimensions, dropna=False, sort=False, observed=True) if dimensions else [("", frame)]
    for group, part in groups:
        prefix = " · ".join(map(str, group)) if isinstance(group, tuple) else str(group)
        for index, label in enumerate(labels):
            yield part, label, f"{prefix} · {label}" if prefix else label, index >= len(fields.y)


def _horizontal(spec):
    if spec.chart in {"funnel", "importance"}:
        return True
    return spec.chart in _ORIENTABLE and (
        spec.orientation == "horizontal" or spec.orientation == "auto" and spec.chart == "horizontal_bar"
    )


def _cartesian(frame, spec):
    chart, fields = spec.chart, spec.fields
    measures = fields.y + fields.secondary
    dimensions = _dimensions(fields)
    if chart in {"pie", "donut", "pareto", "waterfall", "funnel", "treemap", "sunburst"} and len(measures) != 1:
        raise ValueError("Choose one Y measure for this chart.")
    aggregated = any(measure.aggregate != "none" for measure in measures)
    if aggregated and any(field not in dimensions for field in fields.tooltip):
        raise ValueError("Aggregate tooltips must use fields assigned to grouping or axes.")
    if not aggregated:
        dimensions = list(dict.fromkeys(dimensions + fields.tooltip))
    result, labels = grouped_data(frame, dimensions, measures, spec.top_groups)
    if chart in {"stacked_bar", "normalized_bar", "stacked_area", "streamgraph"} and not aggregated and result.duplicated(dimensions).any():
        raise ValueError("Aggregate measures when stacking repeated categories.")
    if chart in {"line", "step_line", "smooth_line", "area", "multiline", "learning", "stacked_area", "streamgraph"}:
        result = result.sort_values(fields.x, kind="stable")
    if chart in {"importance", "pareto"}:
        result = result.sort_values(labels[0], ascending=False, kind="stable")
    if chart == "normalized_bar":
        totals = result.groupby(fields.x, dropna=False)[labels].transform("sum").sum(axis=1)
        result = result.copy()
        result[labels] = result[labels].div(totals.where(totals.ne(0)), axis=0) * 100
    display = result.iloc[:3000]
    layout = {}
    traces = []

    if chart in {"pie", "donut", "treemap", "sunburst", "pareto"}:
        column = labels[0]
        if (result[column] < 0).any() or result[column].sum() <= 0:
            raise ValueError("This chart requires nonnegative values and a positive total.")
        if display[fields.x].duplicated().any():
            raise ValueError("Aggregate the measure to one value per category.")
        if chart == "pareto":
            result = result.assign(**{"Cumulative percent": result[column].cumsum() / result[column].sum() * 100})
            display = result.iloc[:3000]
            traces = [
                {"type": "bar", "x": display[fields.x].tolist(), "y": display[column].tolist(), "name": column},
                _scatter(display[fields.x], display["Cumulative percent"], mode="lines+markers", yaxis="y2", name="Cumulative %"),
            ]
            layout["yaxis2"] = {"overlaying": "y", "side": "right", "range": [0, 100], "ticksuffix": "%"}
        else:
            trace = {"type": "pie" if chart in {"pie", "donut"} else chart,
                     "labels": display[fields.x].astype(str).tolist(), "values": display[column].tolist()}
            if chart in {"treemap", "sunburst"}:
                trace["parents"] = [""] * len(display)
            if chart == "donut":
                trace["hole"] = .58
            traces.append(trace)
        return traces, layout, result, len(display)

    series = list(_series(display, fields, labels))
    if len(series) > 36:
        raise ValueError("Too many plotted series. Filter the grouping fields to at most 36 series.")
    if chart == "streamgraph":
        if (result[labels] < 0).any().any():
            raise ValueError("Streamgraphs require nonnegative components.")
        x = sorted(display[fields.x].dropna().unique())
        if not x:
            raise ValueError("Choose a time axis with recorded values.")
        components = [part.set_index(fields.x)[label].reindex(x, fill_value=0).fillna(0) for part, label, _, _ in series]
        base = -sum(components) / 2
        traces = [_scatter(x, base, mode="lines", line={"width": 0}, showlegend=False, hoverinfo="skip")]
        for values, (_, _, name, _) in zip(components, series):
            base = base + values
            traces.append(_scatter(x, base, mode="lines", fill="tonexty", name=name, customdata=values.tolist(),
                                   hovertemplate="%{x}<br>%{customdata}<extra></extra>"))
        return traces, layout, result, len(display)
    horizontal = _horizontal(spec)
    for part, label, name, secondary in series:
        xs, ys = part[fields.x].tolist(), part[label].tolist()
        trace = {"type": "bar", "x": xs, "y": ys, "name": name}
        if horizontal and chart != "funnel":
            trace.update({"orientation": "h", "x": ys, "y": xs})
        elif chart == "radar":
            trace = {"type": "scatterpolar", "r": ys, "theta": xs, "fill": "toself", "name": name}
        elif chart in {"funnel", "waterfall"}:
            trace["type"] = chart
            if chart == "funnel":
                trace.update({"orientation": "h", "x": ys, "y": xs})
        elif chart in {"line", "step_line", "smooth_line", "area", "multiline", "stacked_area", "learning", "dot", "lollipop"}:
            if chart == "lollipop":
                line_x, line_y = [], []
                for x, y in zip(xs, ys):
                    line_x.extend([x, x, None])
                    line_y.extend([0, y, None])
                traces.append(_scatter(line_x, line_y, mode="lines", opacity=.4, showlegend=False, hoverinfo="skip",
                                       yaxis="y2" if secondary else "y"))
            trace = _scatter(xs, ys, mode="markers" if chart in {"dot", "lollipop"} else "lines+markers", name=name)
            if chart in {"step_line", "smooth_line"}:
                trace["line"] = {"shape": "hv" if chart == "step_line" else "spline"}
            if chart == "area":
                trace["fill"] = "tozeroy"
            if chart == "stacked_area":
                trace["stackgroup"] = "components"
        if secondary:
            axis = "x" if horizontal else "y"
            trace[f"{axis}axis"] = f"{axis}2"
            layout[f"{axis}axis2"] = {"overlaying": axis, "side": "top" if horizontal else "right"}
        if fields.tooltip:
            trace["hovertext"] = [
                "<br>".join(f"{column}: {value}" for column, value in zip(fields.tooltip, values))
                for values in part[fields.tooltip].itertuples(index=False, name=None)
            ]
            trace["hoverinfo"] = "x+y+text"
        traces.append(trace)
    if chart in {"stacked_bar", "normalized_bar"}:
        layout["barmode"] = "stack"
    elif chart == "grouped_bar":
        layout["barmode"] = "group"
    return traces, layout, result, len(display)


def _distribution(frame, spec):
    chart, fields = spec.chart, spec.fields
    column = fields.y[0].column
    source = frame.loc[:, list(dict.fromkeys(filter(None, [column, fields.x, fields.z, fields.legend])))].replace([np.inf, -np.inf], np.nan)
    result = source.dropna(subset=[column])
    if result.empty:
        raise ValueError("No finite observations are selected.")
    traces, layout = [], {}
    display = result
    if chart in {"error_bar", "range_bar"}:
        result = result.dropna(subset=[fields.z])
        display = result.iloc[:3000]
        z = display[fields.z]
        if chart == "error_bar":
            if (result[fields.z] < 0).any():
                raise ValueError("Error magnitudes must be nonnegative.")
            traces.append(_scatter(display[fields.x], display[column], error_y={"type": "data", "array": z.tolist()}))
        else:
            difference = z - display[column]
            if (result[fields.z] < result[column]).any():
                raise ValueError("Range highs must be greater than or equal to the corresponding lows.")
            traces.append({"type": "bar", "x": display[fields.x].tolist(), "y": difference.tolist(), "base": display[column].tolist()})
        return traces, layout, result, len(display)
    grouping = fields.legend or (fields.x if chart in {"box", "violin", "shap"} else "")
    groups = result.groupby(grouping, observed=True, dropna=False, sort=False) if grouping else [(column, result)]
    count = 0
    exports = []
    for name, part in groups:
        count += 1
        if count > 24:
            raise ValueError("Filter the distribution to at most 24 groups.")
        values = part[column].sort_values().to_numpy(dtype=float)
        if chart in {"histogram", "probability_histogram", "cumulative_histogram"}:
            bins, edges = np.histogram(values, bins=30)
            y = bins / len(values) if chart == "probability_histogram" else bins.cumsum() if chart == "cumulative_histogram" else bins
            x = ((edges[:-1] + edges[1:]) / 2).tolist()
            traces.append({"type": "bar", "x": x, "y": y.tolist(), "width": np.diff(edges).tolist(), "name": str(name)})
            exports.append(pd.DataFrame({"Group": str(name), "Bin start": edges[:-1], "Bin end": edges[1:], "Value": y}))
        elif chart == "ecdf":
            unique, frequencies = np.unique(values, return_counts=True)
            y = frequencies.cumsum() / len(values)
            indices = np.unique(np.linspace(0, len(unique)-1, min(2000, len(unique)), dtype=int))
            traces.append(_scatter(unique[indices], y[indices], mode="lines", line={"shape": "hv"}, name=str(name)))
            exports.append(pd.DataFrame({"Group": str(name), column: unique, "Cumulative probability": y}))
        elif chart == "qq":
            indexes = np.unique(np.linspace(0, len(values)-1, min(1500, len(values)), dtype=int))
            x = [NormalDist().inv_cdf((i + .5) / len(values)) for i in indexes]
            traces.append(_scatter(x, values[indexes], name=str(name)))
            exports.append(pd.DataFrame({"Group": str(name), "Theoretical quantile": x, "Observed": values[indexes]}))
        elif chart == "density":
            sample = _sample(part, 2500)[column].to_numpy(dtype=float)
            sd = float(np.std(sample))
            if not sd:
                raise ValueError("Density requires variation in the selected values.")
            bandwidth = 1.06 * sd * len(sample) ** (-.2)
            x = np.linspace(values[0] - 3 * bandwidth, values[-1] + 3 * bandwidth, 150)
            y = np.exp(-.5 * ((x[:, None] - sample) / bandwidth) ** 2).mean(axis=1) / (bandwidth * np.sqrt(2 * np.pi))
            traces.append(_scatter(x, y, mode="lines", fill="tozeroy", name=str(name)))
            exports.append(pd.DataFrame({"Group": str(name), column: x, "Density": y}))
        elif chart == "box":
            q1, med, q3 = np.quantile(values, [.25, .5, .75])
            iqr = q3 - q1
            valid = values[(values >= q1 - 1.5 * iqr) & (values <= q3 + 1.5 * iqr)]
            traces.append({"type": "box", "name": str(name), "q1": [q1], "median": [med], "q3": [q3],
                           "lowerfence": [valid[0]], "upperfence": [valid[-1]], "boxpoints": False})
            exports.append(pd.DataFrame([{"Group": str(name), "Q1": q1, "Median": med, "Q3": q3,
                                          "Lower fence": valid[0], "Upper fence": valid[-1]}]))
        elif chart == "violin":
            observations = _sample(part, 2500)[column].tolist()
            traces.append({"type": "violin", "name": str(name), "y": observations, "box": {"visible": True}})
        else:
            observations = _sample(part, 1600)[column].to_numpy(dtype=float)
            offsets = np.zeros(len(observations))
            if chart in {"strip", "shap"}:
                offsets = np.random.default_rng(42).uniform(-.17, .17, len(observations))
            elif chart == "swarm":
                bins = np.digitize(observations, np.linspace(observations.min(), observations.max(), 42))
                levels = pd.Series(bins).groupby(bins).cumcount().to_numpy()
                offsets = np.where(levels % 2, 1, -1) * ((levels + 1) // 2)
                offsets = offsets * .32 / max(1, np.abs(offsets).max())
            traces.append(_scatter(observations, offsets + count - 1, name=str(name),
                                   marker={"symbol": "line-ns-open" if chart == "rug" else "circle"}))
    if chart in {"rug", "strip", "swarm", "shap"}:
        layout["yaxis"] = {"tickvals": list(range(len(traces))), "ticktext": [trace["name"] for trace in traces]}
    if exports:
        display = pd.concat(exports, ignore_index=True)
        return traces, layout, display, len(result)
    return traces, layout, result, sum(len(trace.get("x") or trace.get("y") or []) for trace in traces)

def _pair_chart(frame, spec):
    f, chart = spec.fields, spec.chart
    x, y = f.x, f.y[0].column
    columns = [x, y, *f.tooltip, *filter(None, [f.legend, f.group, f.color, f.size, f.frame])]
    result = _finite(frame, columns)
    if result.empty:
        raise ValueError("No complete pairs match this selection.")
    if x == y and chart != "residual":
        raise ValueError("Choose two distinct fields for a paired chart.")
    if chart == "residual":
        name = "Residual"
        while name in result:
            name += " (calculated)"
        result[name] = result[x] - result[y]
        display = _sample(result, 3000)
        return [_scatter(display[y], display[name], name="Residual")], {"xaxis": {"title": y}, "yaxis": {"title": name}}, result, len(display)
    if chart == "contour":
        counts, xe, ye = np.histogram2d(result[x], result[y], bins=35)
        a, b = (xe[1:] + xe[:-1]) / 2, (ye[1:] + ye[:-1]) / 2
        exported = pd.DataFrame({x: np.repeat(a, len(b)), y: np.tile(b, len(a)), "Frequency": counts.ravel().astype(int)})
        return [{"type": "contour", "x": a.tolist(), "y": b.tolist(), "z": counts.T.tolist()}], {}, exported, len(result)
    if chart == "hexbin":
        # Convert to axial coordinates, round via cube coordinates, and count every observation.
        xv, yv = result[x].to_numpy(dtype=float), result[y].to_numpy(dtype=float)
        sx, sy = np.ptp(xv) or 1, np.ptp(yv) or 1
        xx, yy = (xv - xv.min()) / sx * 30, (yv - yv.min()) / sy * 30
        q, r = (np.sqrt(3) / 3) * xx - yy / 3, yy * 2 / 3
        s = -q - r
        qr, rr, sr = np.round(q), np.round(r), np.round(s)
        qe, re, se = np.abs(q-qr), np.abs(r-rr), np.abs(s-sr)
        qr = np.where((qe > re) & (qe > se), -rr-sr, qr)
        rr = np.where((re >= qe) & (re > se), -qr-sr, rr)
        bins, values = np.unique(np.column_stack([qr, rr]), axis=0, return_counts=True)
        hx = np.sqrt(3) * (bins[:, 0] + bins[:, 1] / 2) * sx / 30 + xv.min()
        hy = 1.5 * bins[:, 1] * sy / 30 + yv.min()
        exported = pd.DataFrame({x: hx, y: hy, "Frequency": values})
        trace = _scatter(hx, hy, marker={"symbol": "hexagon", "size": 13, "color": values.tolist(), "showscale": True}, text=values.tolist())
        return [trace], {}, exported, len(result)

    def point_trace(part, name=""):
        marker = {}
        if f.size:
            if (part[f.size] < 0).any():
                raise ValueError("Marker size values must be nonnegative.")
            marker.update({"size": part[f.size].tolist(), "sizemode": "area",
                           "sizeref": max(float(result[f.size].max()) / 450, .00001), "sizemin": 3})
        if f.color and pd.api.types.is_numeric_dtype(part[f.color]):
            marker.update({"color": part[f.color].tolist(), "colorscale": "Viridis", "showscale": True,
                           "cmin": result[f.color].min(), "cmax": result[f.color].max()})
        return _scatter(part[x], part[y], name=str(name), marker=marker, hovertext=[
            "<br>".join(f"{field}: {row[field]}" for field in f.tooltip) for row in as_records(part[f.tooltip])
        ] if f.tooltip else None)

    if chart == "animated_bubble":
        groups = list(result.groupby(f.frame, observed=True))
        if len(groups) > 24:
            raise ValueError("Filter the animation to at most 24 frames.")
        frames = [{"name": str(name), "data": [point_trace(_sample(part, 600), str(name))]} for name, part in groups]
        layout = {
            "xaxis": {"range": [result[x].min(), result[x].max()]},
            "yaxis": {"range": [result[y].min(), result[y].max()]},
            "sliders": [{"active": 0, "steps": [{"label": frame["name"], "method": "animate",
                        "args": [[frame["name"]], {"mode": "immediate", "frame": {"duration": 250, "redraw": False}}]}
                        for frame in frames]}],
        }
        return frames[0]["data"], layout, result, sum(len(item["data"][0]["x"]) for item in frames), frames
    display = _sample(result, 3000)
    grouped = list(dict.fromkeys(column for column in [f.legend, f.group, f.color] if column and not (
        column == f.color and pd.api.types.is_numeric_dtype(display[column])
    )))
    groups = list(display.groupby(grouped, observed=True, sort=False)) if grouped else [("", display)]
    if len(groups) > 30:
        raise ValueError("Filter the scatter plot to at most 30 groups.")
    traces = [point_trace(part, name) for name, part in groups]
    layout = {}
    if chart == "regression":
        if len(result) < 2 or result[x].nunique() < 2:
            raise ValueError("Regression requires two or more distinct X values.")
        slope, intercept = np.polyfit(result[x].astype(float), result[y].astype(float), 1)
        bounds = [result[x].min(), result[x].max()]
        traces.append(_scatter(bounds, np.asarray(bounds) * slope + intercept, mode="lines", name="Least-squares fit"))
        result = result.assign(**{"Fitted value": result[x] * slope + intercept})
    if chart == "joint":
        # Marginals use the complete set of paired observations.
        for axis, name, subplot in [("x", x, "y2"), ("y", y, "x2")]:
            counts, edges = np.histogram(result[name], bins=25)
            coords = ((edges[1:] + edges[:-1])/2).tolist()
            traces.append({"type": "bar", "x": coords if axis == "x" else counts.tolist(),
                           "y": counts.tolist() if axis == "x" else coords, "orientation": "v" if axis == "x" else "h",
                           subplot[0] + "axis": subplot, "showlegend": False})
        layout.update({"xaxis": {"domain": [0, .77]}, "yaxis": {"domain": [0, .77]},
                       "xaxis2": {"domain": [.81, 1]}, "yaxis2": {"domain": [.81, 1]}})
    return traces, layout, result, len(display)


def _matrix(frame, spec):
    f, chart = spec.fields, spec.chart
    if chart == "confusion":
        result = frame.dropna(subset=[f.x, f.target])
        if result[f.x].nunique() > 30 or result[f.target].nunique() > 30:
            raise ValueError("Filter the confusion matrix to at most 30 classes per axis.")
        matrix = pd.crosstab(result[f.x], result[f.target])
        trace = {"type": "heatmap", "x": list(map(str, matrix.columns)), "y": list(map(str, matrix.index)), "z": matrix.values.tolist()}
        matrix.columns = matrix.columns.map(str)
        return [trace], {"xaxis": {"title": "Predicted"}, "yaxis": {"title": "Actual"}}, matrix.reset_index(), len(result)
    columns = list(dict.fromkeys(metric.column for metric in f.y + f.secondary))
    if len(columns) < 2 or len(columns) > 8 or chart == "pair" and len(columns) > 5:
        raise ValueError("Choose 2–5 distinct measures for a pair plot or 2–8 for other matrices.")
    result = frame[columns].replace([np.inf, -np.inf], np.nan)
    if chart == "correlation":
        corr = result.corr()
        trace = {"type": "heatmap", "z": corr.values.tolist(), "x": columns, "y": columns, "zmin": -1, "zmax": 1}
        return [trace], {}, corr.rename_axis("Field").reset_index(), len(result)
    result = result.dropna()
    display = _sample(result, 1000 if chart == "parallel" else 400)
    if chart == "parallel":
        return [{"type": "parcoords", "dimensions": [{"label": name, "values": display[name].tolist()} for name in columns]}], {}, result, len(display)
    layout = {"grid": {"rows": len(columns), "columns": len(columns), "pattern": "independent"}}
    traces = []
    for row, metric in enumerate(columns):
        for col, field in enumerate(columns):
            axis = row * len(columns) + col + 1
            suffix = str(axis) if axis > 1 else ""
            if row == col:
                counts, edges = np.histogram(result[field], bins=15)
                trace = {"type": "bar", "x": ((edges[1:] + edges[:-1]) / 2).tolist(), "y": counts.tolist()}
            else:
                trace = _scatter(display[field], display[metric], marker={"size": 3})
            trace.update({"xaxis": "x" + suffix, "yaxis": "y" + suffix, "showlegend": False})
            traces.append(trace)
            if row == len(columns) - 1:
                layout["xaxis" + suffix] = {"title": {"text": field}}
            if col == 0:
                layout["yaxis" + suffix] = {"title": {"text": metric}}
    return traces, layout, result, len(display)


def _result_label(columns, label):
    while label in columns:
        label += " (computed)"
    return label


def _timeline(frame, spec):
    f, chart = spec.fields, spec.chart
    if chart in {"ohlc", "candlestick"}:
        columns = [f.x, f.open, f.high, f.low, f.close]
        result = frame.dropna(subset=columns)[list(dict.fromkeys(columns))].sort_values(f.x)
        if ((result[f.high] < result[[f.open, f.close, f.low]].max(axis=1))
            | (result[f.low] > result[[f.open, f.close, f.high]].min(axis=1))).any():
            raise ValueError("Check that High and Low bracket Open and Close.")
        display = result.tail(1000)
        trace = {"type": chart, "x": display[f.x].tolist(), **{name: display[getattr(f, name)].tolist() for name in ("open", "high", "low", "close")}}
        return [trace], {"xaxis": {"rangeslider": {"visible": False}}}, result, len(display)
    if chart == "gantt":
        columns = list(dict.fromkeys(filter(None, [f.x, f.target, f.legend])))
        result = frame.dropna(subset=[f.x, f.target])[columns]
        if (result[f.target] < result[f.x]).any():
            raise ValueError("Task end times must be on or after their start times.")
        display = result.head(1000)
        duration = (display[f.target] - display[f.x]).dt.total_seconds() * 1000
        labels = display[f.legend].astype(str) if f.legend else display.index.astype(str)
        trace = {"type": "bar", "orientation": "h", "base": display[f.x].tolist(), "x": duration.tolist(), "y": list(labels),
                 "customdata": display[f.target].tolist(), "hovertemplate": "%{y}<br>Start: %{base}<br>End: %{customdata}<extra></extra>"}
        return [trace], {"xaxis": {"type": "date"}}, result, len(display)
    measure = f.y[0]
    if len(f.y + f.secondary) != 1:
        raise ValueError("Choose one Y measure for this time-series operation.")
    result, labels = grouped_data(frame.dropna(subset=[f.x]), [f.x], [measure], spec.top_groups)
    label = labels[0]
    result = result.dropna(subset=[label]).sort_values(f.x, kind="stable")
    if result.empty:
        raise ValueError("No complete time observations are selected.")
    if chart == "calendar":
        dates = result[f.x].dt.normalize()
        if dates.duplicated().any():
            raise ValueError("Aggregate to one observation per calendar day. Use a date-only field for intraday data.")
        first = dates.min() - pd.Timedelta(days=dates.min().weekday())
        week = (dates - first).dt.days // 7
        if week.max() > 260:
            raise ValueError("Filter the calendar to five years or less.")
        matrix = pd.DataFrame({"week": week, "weekday": dates.dt.weekday, "value": result[label]}).pivot(index="weekday", columns="week", values="value")
        matrix = matrix.reindex(index=range(7), columns=range(int(week.max()) + 1))
        trace = {"type": "heatmap", "x": [(first + pd.Timedelta(weeks=int(value))).date().isoformat() for value in matrix.columns],
                 "y": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "z": matrix.values.tolist()}
        return [trace], {}, result, len(result)
    if result[f.x].duplicated().any():
        raise ValueError("Aggregate repeated timestamps before applying a time-series calculation.")
    if chart == "moving_average":
        moving = _result_label(result.columns, "Moving average")
        result[moving] = result[label].rolling(spec.period, min_periods=1).mean()
        plotted = [moving]
    elif chart == "seasonal":
        if len(result) < 2 * spec.period or result[f.x].diff().dropna().nunique() != 1:
            raise ValueError("Seasonal decomposition requires regular intervals and at least two complete cycles.")
        trend, season, residual = [_result_label(result.columns, name) for name in ("Trend", "Seasonal", "Residual")]
        result[trend] = result[label].rolling(spec.period, center=True, min_periods=spec.period).mean()
        phase = np.arange(len(result)) % spec.period
        deviations = result[label] - result[trend]
        seasonal = deviations.groupby(phase).mean()
        result[season] = seasonal.reindex(phase).to_numpy() - seasonal.mean()
        result[residual] = result[label] - result[trend] - result[season]
        plotted = [trend, season, residual]
    else:
        if len(result) < 3:
            raise ValueError("Forecasts require at least three distinct dates.")
        intervals = result[f.x].diff().dropna()
        start = result[f.x].iloc[0]
        as_days = (result[f.x] - start).dt.total_seconds() / 86400
        slope, intercept = np.polyfit(as_days, result[label], 1)
        future = [result[f.x].iloc[-1] + intervals.median() * i for i in range(1, spec.horizon + 1)]
        predicted = [float(slope * ((date - start).total_seconds()/86400) + intercept) for date in future]
        projection = _result_label(result.columns, "Linear projection")
        result = pd.concat([result, pd.DataFrame({f.x: future, projection: predicted})], ignore_index=True)
        plotted = [projection]
    display = result.tail(3000)
    return [_scatter(display[f.x], display[name], mode="lines", name=name) for name in [label, *plotted]], {}, result, len(display)


def _geography(frame, spec):
    f, chart = spec.fields, spec.chart
    if chart == "choropleth":
        result, labels = grouped_data(frame.dropna(subset=[f.location]), [f.location], f.y, spec.top_groups)
        if len(labels) != 1 or result[f.location].duplicated().any():
            raise ValueError("Use one measure and aggregate to a single value per location.")
        values = result[f.location].astype(str).str.strip()
        iso = values.str.fullmatch(r"[A-Za-z]{3}").all()
        mode = "ISO-3" if iso else "country names"
        return [{"type": "choropleth", "locations": (values.str.upper() if iso else values).tolist(),
                 "z": result[labels[0]].tolist(), "locationmode": mode, "colorscale": "Viridis"}], {}, result, len(result)
    coordinate_pairs = [(f.latitude, f.longitude)] + ([(f.x, f.z)] if chart == "geo_flow" else [])
    columns = [column for pair in coordinate_pairs for column in pair] + ([f.size] if chart == "geo_bubble" else [])
    result = _finite(frame, columns)
    for lat, lon in coordinate_pairs:
        if not (result[lat].between(-90, 90) & result[lon].between(-180, 180)).all():
            raise ValueError("Latitude must be between ±90 and longitude between ±180 degrees.")
    if chart == "geo_heat":
        cells = result.assign(Latitude=(result[f.latitude] / 2).round() * 2, Longitude=(result[f.longitude] / 2).round() * 2)
        counts = cells.groupby(["Latitude", "Longitude"]).size().reset_index(name="Count")
        trace = {"type": "scattergeo", "lat": counts["Latitude"].tolist(), "lon": counts["Longitude"].tolist(),
                 "mode": "markers", "marker": {"size": 9, "color": counts["Count"].tolist(), "colorscale": "Hot", "showscale": True},
                 "text": counts["Count"].tolist()}
        return [trace], {}, counts, len(result)
    display = _sample(result, 600 if chart == "geo_flow" else 3000)
    if chart == "geo_flow":
        lat, lon = [], []
        for a, b, c, d in display[[f.latitude, f.longitude, f.x, f.z]].itertuples(index=False, name=None):
            lat.extend([a, c, None]); lon.extend([b, d, None])
        return [{"type": "scattergeo", "lat": lat, "lon": lon, "mode": "lines", "opacity": .55}], {}, result, len(display)
    marker = {"size": 6}
    if chart == "geo_bubble":
        values = display[f.size]
        if (result[f.size] < 0).any():
            raise ValueError("Bubble sizes must be nonnegative.")
        marker.update({"size": values.tolist(), "sizemode": "area", "sizeref": max(float(values.max())/350, .0001), "sizemin": 3})
    return [{"type": "scattergeo", "lat": display[f.latitude].tolist(), "lon": display[f.longitude].tolist(),
             "mode": "markers", "marker": marker}], {}, result, len(display)


def _connections(frame, spec):
    f, chart = spec.fields, spec.chart
    if f.x == f.target:
        raise ValueError("Choose distinct source and target columns.")
    frame = frame.dropna(subset=[f.x, f.target])
    if chart == "sankey":
        if len(f.y) != 1:
            raise ValueError("Choose a single weight measure.")
        result, labels = grouped_data(frame, [f.x, f.target], f.y, spec.top_groups)
        label = labels[0]
        result = result.dropna(subset=[label])
        if (result[label] < 0).any():
            raise ValueError("Flow values must be nonnegative.")
    else:
        label = "Connections"
        while label in (f.x, f.target):
            label += " (count)"
        result = frame.groupby([f.x, f.target], observed=True).size().reset_index(name=label)
    nodes = list(dict.fromkeys(result[f.x].tolist() + result[f.target].tolist()))
    if len(nodes) > 60 or len(result) > 600:
        raise ValueError("Limit this diagram to 60 nodes and 600 links using filters.")
    indices = {node: i for i, node in enumerate(nodes)}
    if chart == "sankey":
        trace = {"type": "sankey", "node": {"label": list(map(str, nodes))},
                 "link": {"source": result[f.x].map(indices).tolist(), "target": result[f.target].map(indices).tolist(),
                          "value": result[label].tolist()}}
        return [trace], {}, result, len(result)
    angles = np.linspace(0, 2*np.pi, num=len(nodes)+1)[:-1]
    coords = dict(zip(nodes, zip(np.cos(angles), np.sin(angles))))
    xs, ys = [], []
    for source, target in result[[f.x, f.target]].itertuples(index=False, name=None):
        a, b = coords[source], coords[target]
        curve = [(1-t)**2*np.array(a) + t*t*np.array(b) for t in np.linspace(0,1,12)] if chart == "chord" else [a, b]
        xs.extend([point[0] for point in curve] + [None])
        ys.extend([point[1] for point in curve] + [None])
    traces = [_scatter(xs, ys, mode="lines", showlegend=False, opacity=.4, hoverinfo="skip")]
    traces.append(_scatter([coords[node][0] for node in nodes], [coords[node][1] for node in nodes],
                           text=list(map(str, nodes)), mode="markers+text", textposition="top center", showlegend=False))
    return traces, {"xaxis": {"visible": False}, "yaxis": {"visible": False, "scaleanchor": "x"}}, result, len(result)


def _diagnostic(frame, spec):
    f = spec.fields
    score = f.y[0].column
    data = _finite(frame, [f.x, score])
    labels = data[f.x].unique()
    if len(labels) != 2 or not data[score].between(0, 1).all():
        raise ValueError("Supply exactly two observed classes and a probability in [0, 1].")
    positives = data[f.x].astype(str).eq(spec.positive)
    if positives.all() or not positives.any():
        raise ValueError("Enter the observed positive class label.")
    counts = pd.DataFrame({"Threshold": data[score], "Positive": positives}).groupby("Threshold", sort=True)["Positive"].agg(["sum", "size"]).iloc[::-1]
    tp = counts["sum"].cumsum() / positives.sum()
    fp = (counts["size"] - counts["sum"]).cumsum() / (~positives).sum()
    precision = counts["sum"].cumsum() / counts["size"].cumsum()
    result = pd.DataFrame({"Threshold": counts.index, "False positive rate": fp.values, "Recall": tp.values, "Precision": precision.values})
    take = np.unique(np.linspace(0, len(result) - 1, min(3000, len(result)), dtype=int)) if len(result) else []
    shown = result.iloc[take]
    if spec.chart == "roc":
        trace = _scatter([0, *shown["False positive rate"]], [0, *shown["Recall"]], mode="lines", name="ROC")
        axes = {"xaxis": {"title": "False positive rate"}, "yaxis": {"title": "True positive rate"}}
    else:
        trace = _scatter([0, *shown["Recall"]], [1, *shown["Precision"]], mode="lines", name="Precision–recall")
        axes = {"xaxis": {"title": "Recall"}, "yaxis": {"title": "Precision"}}
    return [trace], axes, result, len(data)


def _three_dimensional(frame, spec):
    f, chart = spec.fields, spec.chart
    x, y, z = f.x, f.y[0].column, f.z
    if len({x, y, z}) != 3:
        raise ValueError("Choose distinct X, Y, and Z fields.")
    result = _finite(frame, [x, y, z])
    if chart == "surface3d":
        if result[x].nunique() > 100 or result[y].nunique() > 100 or result.duplicated([x, y]).any():
            raise ValueError("A surface requires at most 100 distinct positions per axis and one height per coordinate.")
        matrix = result.pivot(index=y, columns=x, values=z)
        trace = {"type": "surface", "x": matrix.columns.tolist(), "y": matrix.index.tolist(), "z": matrix.values.tolist()}
        return [trace], {}, result, len(result)
    display = _sample(result, 700 if chart == "bar3d" else 3000)
    if chart == "bar3d":
        def half_width(column):
            gaps = np.diff(np.sort(result[column].unique().astype(float)))
            return float(gaps.min()) * .36 if len(gaps) else .36

        dx, dy = half_width(x), half_width(y)
        xs, ys, zs, triangles = [], [], [], []
        faces = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1),
                 (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0)]
        for a, b, c in display.itertuples(index=False, name=None):
            offset = len(xs)
            xs.extend([a - dx, a + dx, a + dx, a - dx] * 2)
            ys.extend([b - dy, b - dy, b + dy, b + dy] * 2)
            zs.extend([min(0, c)] * 4 + [max(0, c)] * 4)
            triangles.extend(tuple(offset + corner for corner in face) for face in faces)
        i, j, k = map(list, zip(*triangles)) if triangles else ([], [], [])
        trace = {"type": "mesh3d", "x": xs, "y": ys, "z": zs, "i": i, "j": j, "k": k,
                 "flatshading": True, "intensity": zs, "colorscale": "Viridis", "name": z}
    else:
        trace = {"type": "scatter3d", "x": display[x].tolist(), "y": display[y].tolist(), "z": display[z].tolist(), "mode": "markers", "marker": {"size": 4}}
    return [trace], {"scene": {"xaxis": {"title": x}, "yaxis": {"title": y}, "zaxis": {"title": z}}}, result, len(display)


def _single_chart(frame, spec):
    chart, f = spec.chart, spec.fields
    if chart in _CART:
        return _cartesian(frame, spec)
    if chart in _DIST:
        return _distribution(frame, spec)
    if chart in _PAIR:
        return _pair_chart(frame, spec)
    if chart in _GEO:
        return _geography(frame, spec)
    if chart in _TIME:
        return _timeline(frame, spec)
    if chart in {"correlation", "confusion", "pair", "parallel"}:
        return _matrix(frame, spec)
    if chart in {"sankey", "network", "chord"}:
        return _connections(frame, spec)
    if chart in {"roc", "precision_recall"}:
        return _diagnostic(frame, spec)
    if chart in {"scatter3d", "bar3d", "surface3d"}:
        return _three_dimensional(frame, spec)
    if chart in {"gauge", "bullet"}:
        if len(f.y + f.secondary) != 1:
            raise ValueError("Choose one measure for the indicator.")
        result, labels = grouped_data(frame, [], f.y)
        values = result[labels[0]].dropna()
        if len(values) != 1:
            raise ValueError("An indicator needs an aggregation or exactly one nonmissing input row.")
        value = float(values.iloc[0])
        upper = max(value, spec.benchmark, 0)
        lower = min(value, spec.benchmark, 0)
        if upper == lower:
            upper += 1
        trace = {"type": "indicator", "mode": "number+gauge+delta", "value": value,
                 "delta": {"reference": spec.benchmark}, "gauge": {"shape": "bullet" if chart == "bullet" else "angular",
                 "axis": {"range": [lower, upper]}, "threshold": {"value": spec.benchmark}}, "title": {"text": labels[0]}}
        return [trace], {}, result, len(frame)
    raise ValueError("Choose a supported chart.")


def make_chart(frame, spec, profiles):
    if spec.chart not in CATALOG:
        raise ValueError("Choose a supported chart.")
    f = spec.fields
    if f.values and not f.y:
        from app.models.studio import StudioMeasure
        f = f.model_copy(update={"y": [StudioMeasure(column=f.values)]})
        spec = spec.model_copy(update={"fields": f})
    errors = reasons(spec, profiles, spec.chart)
    if errors:
        raise ValueError(" ".join(errors))
    chart = spec.chart
    if spec.top_groups and chart not in _AGGREGATED:
        raise ValueError("Top groups is available for charts with grouped measures.")
    if f.size and chart not in {"scatter", "bubble", "regression", "cluster", "animated_bubble", "geo_bubble", "joint"}:
        raise ValueError("Size applies to scatter, bubble, and supported geographic charts.")
    if frame.empty:
        return [], {}, frame[f.columns()], 0, []
    facet_keys = list(dict.fromkeys(key for key in (f.facet_row, f.facet_col) if key))
    if not facet_keys:
        result = _single_chart(frame, spec)
        return result if len(result) == 5 else (*result, [])
    row_keys = list(frame[f.facet_row].dropna().unique()) if f.facet_row else [""]
    col_keys = list(frame[f.facet_col].dropna().unique()) if f.facet_col else [""]
    if not row_keys or not col_keys or len(row_keys) * len(col_keys) > 12:
        raise ValueError("Facets require 1–12 nonblank row and column combinations.")
    if f.facet_row and f.facet_row == f.facet_col:
        raise ValueError("Use distinct fields for facet rows and columns.")
    if f.secondary:
        raise ValueError("Remove the secondary axis before adding facets.")
    traces, data, plotted = [], [], 0
    style = {"grid": {"rows": len(row_keys), "columns": len(col_keys), "pattern": "independent"}, "annotations": []}
    for key, part in frame.groupby(facet_keys, observed=True, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        row, column = (key[0] if f.facet_row else ""), (key[-1] if f.facet_col else "")
        a, b = row_keys.index(row), col_keys.index(column)
        index = a * len(col_keys) + b + 1
        suffix = str(index) if index > 1 else ""
        part_traces, _, table, count = _single_chart(part, spec)[:4]
        for trace in part_traces:
            trace.update({"xaxis": "x" + suffix, "yaxis": "y" + suffix, "showlegend": index == 1})
        text = " · ".join(str(value) for value in key)
        style["annotations"].append({"xref": "x" + suffix + " domain", "yref": "y" + suffix + " domain",
                                      "x": .5, "y": 1, "yshift": 9, "text": text, "showarrow": False})
        traces.extend(part_traces)
        data.append(table.assign(**{field: value for field, value in zip(facet_keys, key)}))
        plotted += count
    return traces, style, pd.concat(data, ignore_index=True), plotted, []


def studio_result(frame, spec, profiles):
    traces, layout, exported, plotted, frames = make_chart(frame, spec, profiles)
    fields = spec.fields
    measure_title = fields.y[0].column if len(fields.y) == 1 else fields.values
    x_title, y_title = (measure_title, fields.x) if _horizontal(spec) else (fields.x, measure_title)
    layout["xaxis"] = {"title": {"text": x_title}, **layout.get("xaxis", {})}
    layout["yaxis"] = {"title": {"text": y_title}, **layout.get("yaxis", {})}
    evidence = {
        "engine": "Pandas and NumPy", "plan": spec.model_dump(mode="json"), "selected_rows": len(frame),
        "result_rows": len(exported), "plotted_observations": plotted,
        "method": CATALOG[spec.chart]["why"],
    }
    notes = []
    if spec.chart in {"forecast", "moving_average", "seasonal"}:
        notes.append("Calculated from the selected dates. A forecast is a linear projection, with no confidence interval.")
    if spec.chart in {"density", "violin"} and len(frame) > 2500:
        notes.append("Distribution estimates use at most 2,500 reproducibly sampled observations per group.")
    if plotted < len(frame) and (spec.chart in _PAIR | _GEO | _DIST | {"parallel", "pair", "scatter3d", "bar3d", "network", "chord"}):
        notes.append(f"The display uses {plotted:,} observations or groups. Export includes the full computed result.")
    if plotted < len(exported) and spec.chart in _CART | _TIME:
        notes.append(f"The display shows {plotted:,} of {len(exported):,} result rows.")
    if spec.chart in {"roc", "precision_recall"} and len(exported) > 3000:
        notes.append("The display keeps up to 3,000 evenly spaced thresholds. Data export includes every observed threshold.")
    if spec.chart == "qq" and len(frame) > 1500:
        notes.append("Q–Q coordinates use up to 1,500 evenly spaced ranks per group.")
    if spec.chart == "ecdf" and len(frame) > 2000:
        notes.append("The display keeps up to 2,000 evenly spaced cumulative points per group. Data export includes every distinct value.")
    if fields.x and spec.chart in _CART | _PAIR:
        evidence["cross_field"] = fields.x
        evidence["cross_axis"] = "y" if _horizontal(spec) else "label" if spec.chart in {"pie", "donut", "treemap", "sunburst"} else "x"
        if spec.chart in {"hexbin", "residual", "radar", "regression", "animated_bubble"}:
            evidence.pop("cross_field")
    return clean({"chart": {"data": traces, "layout": layout, "frames": frames, "engine": "full" if spec.chart in _FULL else "cartesian"},
                  "evidence": evidence, "notes": notes, "columns": list(exported.columns), "rows": as_records(exported.head(30))}), exported
