import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3, Database, Download, Filter, Layers3, PanelBottom, PanelLeft, PanelRight, Plus } from "lucide-react";
import { getStudioCatalog, getStudioRows, getStudioSource, listStudioDashboards, renderStudioChart } from "../api/client.js";
import StudioDashboard from "../components/StudioDashboard.jsx";
import StudioFigure, { plotFigure } from "../components/StudioFigure.jsx";
import StudioSourcePanel from "../components/StudioSourcePanel.jsx";
import StudioRows from "../components/StudioRows.jsx";
import { Bindings, errorText, FieldSelect, FilterEditor, FormatEditor, initialStyle, MAX_DASHBOARD_CHARTS, ResizeGrip, Section, TextField } from "../components/StudioControls.jsx";
import { useDataset } from "../context/DatasetContext.jsx";
import { useStored, useWorkspace } from "../context/WorkspaceContext.jsx";
import "./studio.css";

const emptyFields = { y: [], secondary: [], tooltip: [] };
const initialSelection = { mode: "all", checked: [], excluded: [], first: 1, last: 100, n: 100, order_by: "", seed: 42, missing: "keep", deduplicate: false };
const initialOptions = { orientation: "auto", top_groups: "", period: 7, horizon: 7, benchmark: "", positive: "" };
const freshDashboard = () => ({ id: crypto.randomUUID(), name: "Untitled dashboard", charts: [], filters: [] });
const number = (value) => value == null ? "—" : Number(value).toLocaleString();

function readyFilters(filters) {
  return filters.filter((rule) => rule.column && (
    rule.op === "in" ? rule.values.some((value) => value.trim() !== "") : rule.op === "between" ? rule.value && rule.end :
      ["missing", "present"].includes(rule.op) || rule.value !== ""
  )).map((rule) => ({ ...rule, values: rule.values.map((value) => value.trim()).filter(Boolean) }));
}

function availability(item, fields, profiles, options) {
  const types = Object.fromEntries(profiles.map((profile) => [profile.name, profile.kind]));
  const ys = [...(fields.y?.length ? fields.y : fields.values ? [{ column: fields.values, aggregate: "none" }] : []), ...(fields.secondary || [])];
  const requirements = item.id === "cluster" ? { ...item.requires, legend: "any" } : item.requires;
  const missing = Object.entries(requirements).flatMap(([role, type]) => {
    if (role === "y") {
      if (ys.length < (type === "numeric_many" ? 2 : 1)) return [type === "numeric_many" ? "two Y measures" : "Y measure"];
      if (type.startsWith("numeric") && ys.some((measure) => types[measure.column] !== "numeric")) return ["numeric Y measures"];
      if (type === "measure" && ys.some((measure) => types[measure.column] !== "numeric" && !["count", "nunique"].includes(measure.aggregate))) return ["numeric or counted Y measures"];
      return [];
    }
    return !fields[role] || type !== "any" && types[fields[role]] !== type ? [role.replaceAll("_", " ")] : [];
  });
  if (item.max_y && ys.length > item.max_y) missing.push("one Y measure");
  if (!item.aggregates && ys.some((measure) => measure.aggregate !== "none")) missing.push("No aggregation");
  if (!item.secondary && fields.secondary?.length) missing.push("no secondary axis");
  if (["gauge", "bullet"].includes(item.id) && options.benchmark === "") missing.push("benchmark");
  if (["roc", "precision_recall"].includes(item.id) && !options.positive) missing.push("positive class");
  return missing;
}

function recommendationScore(item, fields, profiles, metadata, intent) {
  const profile = profiles.find((entry) => entry.name === fields.x);
  let score = item.family === intent ? 35 : 0;
  if (profile?.kind === "datetime" && item.family === "Time series") score += 16;
  if (metadata?.rows > 4000 && ["hexbin", "histogram", "correlation", "contour"].includes(item.id)) score += 10;
  if (profile?.distinct > 12 && ["bar", "horizontal_bar"].includes(item.id)) score += 4;
  if (profile?.distinct > 12 && ["pie", "donut"].includes(item.id)) score -= 15;
  if ((fields.y?.length || 0) > 1 && ["multiline", "grouped_bar", "correlation", "pair"].includes(item.id)) score += 7;
  if ((fields.y?.length || 0) === 1 && ["bar", "line", "scatter", "histogram"].includes(item.id)) score += 5;
  if (metadata?.rows < 50 && ["forecast", "seasonal", "density"].includes(item.id)) score -= 12;
  const relation = metadata?.relationships?.find(({ x, y }) =>
    (x === fields.x && y === fields.y?.[0]?.column) || (y === fields.x && x === fields.y?.[0]?.column));
  const relationshipChart = ["scatter", "regression", "hexbin", "contour", "joint"].includes(item.id);
  if (relation && relationshipChart) score += 10 * Math.abs(relation.r);
  const reason = relation && relationshipChart ? " Source sample Pearson r = " + relation.r.toFixed(2) + "." :
    profile?.kind === "datetime" && item.family === "Time series" ? " The X field contains dates." :
    metadata?.rows > 4000 && ["hexbin", "histogram", "contour"].includes(item.id) ? " Bins summarize larger selections." : "";
  return { ...item, score, reason };
}

export default function VisualStudio() {
  const { dataset, datasets, rememberDataset } = useDataset();
  const library = datasets.length ? datasets : dataset ? [dataset] : [];
  const { theme, notify } = useWorkspace();
  const [source, setSource] = useState(() => ({ dataset_id: dataset?.dataset_id || library[0]?.dataset_id || "", joins: [], allow_expansion: false }));
  const [metadata, setMetadata] = useState(null);
  const [sourceError, setSourceError] = useState("");
  const [catalog, setCatalog] = useState([]);
  const [catalogError, setCatalogError] = useState("");
  const [fields, setFields] = useState(emptyFields);
  const [selection, setSelection] = useState(initialSelection);
  const [filters, setFilters] = useState([]);
  const [style, setStyle] = useState(initialStyle);
  const [options, setOptions] = useState(initialOptions);
  const [chart, setChart] = useState("bar");
  const [intent, setIntent] = useState("Comparison");
  const [rowSearch, setRowSearch] = useState("");
  const [chartSearch, setChartSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [preview, setPreview] = useState(null);
  const [previewPending, setPreviewPending] = useState(false);
  const [result, setResult] = useState(null);
  const [rendered, setRendered] = useState(null);
  const [rendering, setRendering] = useState(false);
  const [error, setError] = useState("");
  const [previewError, setPreviewError] = useState("");
  const [format, setFormat] = useState("png");
  const [exporting, setExporting] = useState(false);
  const [tab, setTab] = useState("Fields");
  const [mode, setMode] = useState("Builder");
  const [panels, setPanels] = useStored("insight-studio-panels", { fields: true, options: true, rows: true, left: 221, right: 268, bottom: 250 });
  const [dashboard, setDashboard] = useState(freshDashboard);
  const [saved, setSaved] = useState([]);
  const [editing, setEditing] = useState("");
  const plot = useRef(null);
  const preserve = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    getStudioCatalog(controller.signal).then(setCatalog).catch((err) => { if (!controller.signal.aborted) setCatalogError(errorText(err)); });
    listStudioDashboards(controller.signal).then(setSaved).catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!source.dataset_id) return;
    const controller = new AbortController();
    setMetadata(null); setSourceError("");
    getStudioSource(source, controller.signal).then((profile) => {
      if (controller.signal.aborted) return;
      setMetadata(profile);
      if (preserve.current) { preserve.current = false; return; }
      const numeric = profile.columns.find((item) => item.kind === "numeric" && !/(^|_)id$/i.test(item.name))
        || profile.columns.find((item) => item.kind === "numeric");
      const dimension = profile.columns.find((item) => ["categorical", "boolean", "datetime"].includes(item.kind)) || profile.columns[0];
      const measure = numeric || profile.columns.find((item) => item.name !== dimension?.name) || dimension;
      setFields({ ...emptyFields, x: dimension?.name || "", y: measure ? [{ column: measure.name, aggregate: numeric ? "sum" : "count", percentile: 90 }] : [] });
      setChart("bar");
    }).catch((err) => { if (!controller.signal.aborted) setSourceError(errorText(err)); });
    return () => controller.abort();
  }, [source]);

  const profiles = metadata?.columns || [];
  const filterPlan = useMemo(() => readyFilters(filters), [filters]);
  const baseQuery = useMemo(() => ({ source, fields, filters: filterPlan, search: rowSearch, selection,
    top_groups: options.top_groups === "" ? null : Number(options.top_groups) }), [source, fields, filterPlan, rowSearch, selection, options.top_groups]);
  const spec = useMemo(() => ({ ...baseQuery, chart, orientation: options.orientation, period: Number(options.period), horizon: Number(options.horizon),
    benchmark: options.benchmark === "" ? null : Number(options.benchmark), positive: options.positive }), [baseQuery, chart, options]);
  const chartOption = catalog.find((item) => item.id === chart);
  const need = chartOption ? availability(chartOption, fields, profiles, options) : [];
  const mayRender = Boolean(metadata && chartOption && !need.length);
  const canExport = Boolean(result?.chart?.data?.length && rendered === spec && !rendering);
  const recommended = catalog.filter((item) => !availability(item, fields, profiles, options).length)
    .map((item) => recommendationScore(item, fields, profiles, metadata, intent))
    .sort((first, second) => second.score - first.score).slice(0, 4);

  useEffect(() => {
    if (!metadata || mode !== "Builder" || !panels.rows) return;
    const controller = new AbortController();
    setPreviewPending(true); setPreviewError("");
    const timer = setTimeout(() => getStudioRows(baseQuery, offset, controller.signal)
      .then((value) => { if (!controller.signal.aborted) setPreview(value); })
      .catch((err) => { if (!controller.signal.aborted) setPreviewError(errorText(err)); })
      .finally(() => { if (!controller.signal.aborted) setPreviewPending(false); }), 110);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [metadata, baseQuery, offset, mode, panels.rows]);

  useEffect(() => {
    if (!mayRender || mode !== "Builder") { setRendering(false); return; }
    const controller = new AbortController();
    setRendering(true); setError("");
    const timer = setTimeout(() => renderStudioChart(spec, controller.signal)
      .then((data) => { if (!controller.signal.aborted) { setResult(data); setRendered(spec); } })
      .catch((err) => { if (!controller.signal.aborted) setError(errorText(err)); })
      .finally(() => { if (!controller.signal.aborted) setRendering(false); }), 140);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [mayRender, mode, spec]);

  const onPlotReady = useCallback((value) => { plot.current = value; }, []);

  function changeSource(next) {
    preserve.current = false;
    setSource(next); setFields(emptyFields); setSelection(initialSelection); setFilters([]); setRowSearch(""); setOffset(0);
    setPreview(null); setResult(null); setRendered(null); setEditing("");
  }

  function open(tile) {
    preserve.current = true;
    setSource(tile.query.source); setFields(tile.query.fields); setSelection(tile.query.selection);
    setFilters(tile.query.filters); setRowSearch(tile.query.search);
    setOptions({ ...initialOptions, ...Object.fromEntries(Object.keys(initialOptions).map((key) => [key, tile.query[key] ?? initialOptions[key]])) });
    setChart(tile.query.chart); setStyle({ ...initialStyle, ...tile.style });
    setOffset(0); setPreview(null); setResult(null); setRendered(null); setEditing(tile.id); setMode("Builder");
  }

  function addToDashboard() {
    if (!canExport || (!editing && dashboard.charts.length >= MAX_DASHBOARD_CHARTS)) return;
    const old = dashboard.charts.find((item) => item.id === editing);
    const tile = { id: old?.id || crypto.randomUUID(), title: style.title || chartOption.label,
      query: spec, style, width: old?.width || 6, height: old?.height || 380 };
    setDashboard({ ...dashboard, charts: old ? dashboard.charts.map((item) => item.id === old.id ? tile : item) : [...dashboard.charts, tile] });
    setEditing(""); notify(old ? "Visualization updated" : "Visualization added"); setMode("Dashboard");
  }

  async function download() {
    if (!canExport) return;
    setExporting(true);
    try {
      const { studioExport } = await import("../utils/studioExport.js");
      const activePlot = plot.current;
      const current = activePlot?.result === result && activePlot.style === style && activePlot.theme === theme;
      await studioExport(format, spec, style, plotFigure(result.chart, style, theme), current ? activePlot : null);
      notify("Visualization exported");
    } catch (err) { notify(errorText(err)); }
    finally { setExporting(false); }
  }

  const toggle = (key) => setPanels({ ...panels, [key]: !panels[key] });
  const changePanel = (key, value) => setPanels((current) => ({ ...current, [key]: value }));
  const option = (key, value) => setOptions((current) => ({ ...current, [key]: value }));
  const sharedProfiles = [...new Map([...library.flatMap((item) => (item.column_names || []).map((name) => ({ name }))), ...profiles].map((item) => [item.name, item])).values()];
  const families = [...new Set(catalog.map((item) => item.family))];
  const shownCatalog = catalog.filter((item) => !chartSearch || (item.label + " " + item.family).toLowerCase().includes(chartSearch.toLowerCase()) || item.id === chart);

  return <div className="visual-studio">
    <header className="studio-top">
      <div className="studio-identity"><span className="studio-icon"><BarChart3 size={19} /></span>
        <div><h1>Visual Studio</h1><p>Interactive visualization builder</p></div></div>
      <div className="studio-mode" aria-label="Visual Studio views">{["Builder", "Dashboard"].map((view) =>
        <button key={view} className={mode === view ? "active" : ""} aria-pressed={mode === view} onClick={() => setMode(view)}>{view}</button>)}</div>
      <div className="studio-header-actions">
        {mode === "Builder" && <>
          <button className="icon-button" title="Dataset fields" aria-label="Toggle dataset fields" aria-pressed={panels.fields} onClick={() => toggle("fields")}><PanelLeft size={17} /></button>
          <button className="icon-button" title="Chart configuration" aria-label="Toggle chart configuration" aria-pressed={panels.options} onClick={() => toggle("options")}><PanelRight size={17} /></button>
          <button className="icon-button" title="Dataset preview" aria-label="Toggle dataset preview" aria-pressed={panels.rows} onClick={() => toggle("rows")}><PanelBottom size={17} /></button>
          <button className="button primary" disabled={!canExport || (!editing && dashboard.charts.length >= MAX_DASHBOARD_CHARTS)} onClick={addToDashboard}><Plus size={15} /> {editing ? "Update dashboard chart" : "Add to dashboard"}</button>
        </>}
      </div>
    </header>
    {sourceError && <div className="error-banner studio-alert" role="alert">{sourceError}</div>}
    {catalogError && <div className="error-banner studio-alert" role="alert">{catalogError}</div>}
    {mode === "Dashboard" ? <StudioDashboard {...{ dashboard, setDashboard, saved, setSaved, open }} profiles={sharedProfiles} />
      : !library.length ? <div className="studio-intro"><span className="studio-icon"><Database size={25} /></span>
        <h2>Start with a dataset</h2><p>Import a file to build custom charts from its fields and rows.</p><Link className="button primary" to="/">Import dataset</Link>
      </div> : <div className="studio-grid" data-fields={panels.fields} data-options={panels.options} data-rows={panels.rows}
        style={{ "--studio-left": panels.left + "px", "--studio-right": panels.right + "px", "--studio-bottom": panels.bottom + "px" }}>
      {panels.fields && <aside className="studio-pane studio-source">
        <div className="studio-pane-title"><Database size={15} /><h2>Data</h2></div>
        <div className="studio-pane-content"><StudioSourcePanel key={source.dataset_id + JSON.stringify(source.joins)}
          datasets={library} {...{ source, changeSource, metadata, fields, setFields, rememberDataset }} /></div>
        <ResizeGrip label="Resize dataset fields" orientation="vertical" value={panels.left} update={(value) => changePanel("left", value)} min={175} max={320} />
      </aside>}
      <section className="studio-canvas" aria-label="Visualization canvas">
        <div className="studio-canvas-header">
          <div><h2>{style.title || chartOption?.label || "Chart"}</h2><p>{number(preview?.selected ?? result?.evidence?.selected_rows)} selected rows
            {result?.cached && rendered === spec ? " · Cached aggregation" : ""}</p></div>
          <div className="studio-inline studio-export">
            <select aria-label="Export format" value={format} onChange={(event) => setFormat(event.target.value)}>
              {["png", "svg", "pdf", "csv", "xlsx", "html", "json"].map((item) => <option key={item}>{item}</option>)}
            </select>
            <button className="button secondary" onClick={download} disabled={!canExport || exporting}><Download size={14} /> {exporting ? "Exporting…" : "Export"}</button>
          </div>
        </div>
        {rendering && <div className="studio-busy" role="status"><i /> Updating chart from selected data…</div>}
        {error && <div className="error-banner" role="alert">{error}</div>}
        {!mayRender && <div className="studio-chart-empty"><BarChart3 size={28} />
          {need.length ? "Configure " + need.join(", ") + " to use this chart." : sourceError ? "Resolve the dataset configuration to continue." : "Reading dataset fields…"}</div>}
        {mayRender && result && !error && <StudioFigure {...{ result, style, theme, onPlotReady }} />}
        {mayRender && !result && !error && <div className="studio-chart-empty"><BarChart3 size={28} />Preparing your chart…</div>}
        {result && rendered === spec && <div className="studio-evidence">
          {result.notes.map((note) => <p key={note}>{note}</p>)}
          <details><summary><Layers3 size={13} /> Visualization evidence</summary>
            <p>{result.evidence.engine} · {number(result.evidence.source_rows)} source rows · {number(result.evidence.result_rows)} result rows</p>
            <p>{result.evidence.method}</p>
            <pre>{JSON.stringify({ sources: metadata?.sources, ...result.evidence.plan }, null, 2)}</pre>
          </details>
        </div>}
      </section>
      {panels.options && <aside className="studio-pane studio-options">
        <ResizeGrip label="Resize chart configuration" orientation="vertical" value={panels.right} update={(value) => changePanel("right", value)} min={221} max={380} opposite />
        <div className="studio-pane-title"><Filter size={15} /><h2>Configure</h2></div>
        <div className="studio-config-tabs">{["Fields", "Format", "Filters"].map((item) =>
          <button key={item} aria-pressed={tab === item} className={tab === item ? "active" : ""} onClick={() => setTab(item)}>{item}</button>)}</div>
        <div className="studio-pane-content">
          {tab === "Fields" ? <>
            <TextField label="Search chart types" value={chartSearch} placeholder="Find a chart…" onChange={setChartSearch} />
            <label className="studio-label"><span>Chart type · {catalog.length} options</span>
              <select aria-label="Chart type" value={chart} onChange={(event) => setChart(event.target.value)}>
                {families.map((family) => <optgroup key={family} label={family}>{shownCatalog.filter((item) => item.family === family).map((item) =>
                  <option key={item.id} value={item.id}>{item.label}{availability(item, fields, profiles, options).length ? " · needs fields" : ""}</option>)}</optgroup>)}
              </select></label>
            {chartOption && <p className="studio-muted">{chartOption.why}</p>}
            <Section title="Recommendations" open>
              <FieldSelect label="Analytical intent" value={intent} placeholder="" items={families} onChange={setIntent} />
              {!recommended.length && <p className="studio-muted">Assign fields to see compatible charts.</p>}
              {recommended.map((item) => <button className="studio-recommend" key={item.id} onClick={() => setChart(item.id)}>
                <strong>{item.label}</strong><small>{item.why}{item.reason}</small>
              </button>)}
            </Section>
            <Bindings {...{ fields, setFields, profiles }} />
            <Section title="Analytical inputs" open={["roc", "precision_recall", "gauge", "bullet", "moving_average", "forecast", "seasonal"].includes(chart)}>
              {["roc", "precision_recall"].includes(chart) && <TextField label="Positive class label" value={options.positive} onChange={(value) => option("positive", value)} />}
              {["gauge", "bullet"].includes(chart) && <TextField label="Benchmark" type="number" step="any" value={options.benchmark} onChange={(value) => option("benchmark", value)} />}
              {["moving_average", "seasonal"].includes(chart) && <TextField label="Period (observations)" type="number" min="2" max="365" value={options.period} onChange={(value) => option("period", Math.max(2, Math.min(365, Number(value))))} />}
              {chart === "forecast" && <TextField label="Forecast periods" type="number" min="1" max="90" value={options.horizon} onChange={(value) => option("horizon", Math.max(1, Math.min(90, Number(value))))} />}
              <TextField label="Top groups (optional)" type="number" min="1" max="1000" value={options.top_groups} onChange={(value) => option("top_groups", value === "" ? "" : Math.min(1000, Math.max(1, Number(value))))} />
            </Section>
          </> : tab === "Format" ? <FormatEditor {...{ style, setStyle }} orientation={chartOption?.orientation ? options.orientation : null}
            setOrientation={(value) => option("orientation", value)} /> : <>
            <p className="studio-muted">Conditions are applied in order. Search and row selection refine the result.</p>
            <FilterEditor filters={filters} setFilters={(items) => { setOffset(0); setFilters(items); }} profiles={profiles} />
          </>}
        </div>
      </aside>}
      {panels.rows && <section className="studio-pane studio-bottom" aria-label="Dataset preview">
        <ResizeGrip label="Resize dataset preview" orientation="horizontal" value={panels.bottom} update={(value) => changePanel("bottom", value)} min={170} max={520} opposite />
        <div className="studio-pane-title"><PanelBottom size={15} /><h2>Dataset preview</h2><span>{number(preview?.selected)} selected</span></div>
        {previewError && <div className="error-banner" role="alert">{previewError}</div>}
        <StudioRows data={preview} select={setSelection} {...{ selection, profiles, offset, setOffset }} pending={previewPending} search={rowSearch} setSearch={setRowSearch} />
      </section>}
    </div>}
  </div>;
}
