import { useEffect, useRef, useState } from "react";
import { LineChart, LoaderCircle } from "lucide-react";
import { getDatasetChart } from "../api/client.js";
import ChartCard from "./ChartCard.jsx";

const types = ["bar", "line", "area", "scatter", "donut"];
const control = (label, value, list, change, disabled) => <label className="plot-field"><span>{label}</span>
  <select value={value} onChange={(event) => change(event.target.value)} disabled={disabled}>
    {list.map((item) => <option key={item} value={item}>{item || "None"}</option>)}</select>
</label>;

export default function ChartExplorer({ dataset }) {
  const columns = dataset.column_names || [];
  const numeric = columns.filter((column) => /int|float|decimal/i.test(dataset.dtypes?.[column] || ""));
  const dates = columns.filter((column) => /date|time/i.test(dataset.dtypes?.[column] || ""));
  const categorical = columns.filter((column) => !numeric.includes(column));
  const [kind, setKind] = useState("bar");
  const [measure, setMeasure] = useState(numeric.find((column) => !/(^|_)id$/i.test(column)) || numeric[0] || "");
  const [dimension, setDimension] = useState(categorical[0] || columns[0] || "");
  const [aggregate, setAggregate] = useState(numeric.length ? "sum" : "count");
  const [filterColumn, setFilterColumn] = useState("");
  const [filterValue, setFilterValue] = useState("");
  const [dateColumn, setDateColumn] = useState(dates[0] || "");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [pending, setPending] = useState(false);
  const [plot, setPlot] = useState(null);
  const [error, setError] = useState("");
  const request = useRef(null);

  useEffect(() => () => request.current?.abort(), []);

  function changeKind(next) {
    setKind(next);
    if (next === "scatter") {
      setDimension(numeric.find((column) => column !== measure) || numeric[0] || "");
    } else if ((next === "line" || next === "area") && dates.length) setDimension(dates[0]);
    else if (!columns.includes(dimension)) setDimension(columns[0] || "");
  }

  async function generate(event) {
    event.preventDefault();
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    setError("");
    try {
      const result = await getDatasetChart(dataset.dataset_id, {
        kind, dimension, measure, aggregate,
        filter_column: filterValue.trim() ? filterColumn : "",
        filter_value: filterValue,
        date_column: dateColumn,
        ...(start ? { start } : {}), ...(end ? { end } : {}),
      }, controller.signal);
      if (!controller.signal.aborted) setPlot({ ...result, title: kind === "scatter" ? measure + " vs. " + dimension : dimension + " · " + (aggregate === "count" ? "Row count" : aggregate + " of " + measure) });
    } catch (err) {
      if (!controller.signal.aborted) setError(typeof err.response?.data?.detail === "string" ? err.response.data.detail : "The chart could not be generated.");
    } finally { if (!controller.signal.aborted) setPending(false); }
  }

  const scatter = kind === "scatter";
  const valid = dimension && (scatter ? measure && numeric.includes(dimension) && measure !== dimension : aggregate === "count" || measure);
  return <section className="space-y-3">
    <form className="panel p-4" onSubmit={generate}>
      <div className="flex items-center gap-2 mb-3"><LineChart size={17} className="text-amber-400" /><h2 className="font-semibold text-sm">Chart builder</h2></div>
      <div className="plot-controls">
        {control("Chart type", kind, types, changeKind)}
        {control(scatter ? "X axis" : "Dimension", dimension, scatter ? numeric : columns, setDimension)}
        {control(scatter ? "Y axis" : "Measure", measure, ["", ...numeric], setMeasure, !scatter && aggregate === "count")}
        {!scatter && control("Aggregate", aggregate, numeric.length ? ["sum", "mean", "count"] : ["count"], setAggregate)}
      </div>
      <details className="mt-3 border-t border-line pt-3"><summary className="cursor-pointer text-xs text-ink-300">Filters and date range</summary>
        <div className="plot-controls mt-3">
          {control("Filter column", filterColumn, ["", ...columns], setFilterColumn)}
          <label className="plot-field"><span>Exact value</span><input className="field" value={filterValue} disabled={!filterColumn} onChange={(event) => setFilterValue(event.target.value)} /></label>
          {control("Date column", dateColumn, ["", ...dates, ...categorical.filter((column) => !dates.includes(column))], setDateColumn)}
          <label className="plot-field"><span>Start date</span><input className="field" type="date" value={start} disabled={!dateColumn} onChange={(event) => setStart(event.target.value)} /></label>
          <label className="plot-field"><span>End date</span><input className="field" type="date" value={end} disabled={!dateColumn} onChange={(event) => setEnd(event.target.value)} /></label>
        </div>
      </details>
      <button type="submit" className="button primary mt-3" disabled={!valid || pending}>{pending ? <><LoaderCircle size={15} className="animate-spin" /> Computing…</> : "Run chart"}</button>
    </form>
    {error && <div className="error-banner" role="alert">{error}</div>}
    {plot?.chart && <ChartCard chart={plot.chart} title={plot.title} subtitle={plot.note} height={360} />}
    {plot && !plot.chart && <p className="text-xs text-ink-500" role="status">{plot.note}</p>}
  </section>;
}
