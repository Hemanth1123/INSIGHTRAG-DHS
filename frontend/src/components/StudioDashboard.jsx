import { useEffect, useMemo, useRef, useState } from "react";
import { BarChart3, Copy, Download, Filter, GripVertical, Pencil, Plus, Save, Trash2, X } from "lucide-react";
import { deleteStudioDashboard, getStudioSource, renderStudioChart, saveStudioDashboard } from "../api/client.js";
import { downloadFile } from "../utils/export.js";
import { useWorkspace } from "../context/WorkspaceContext.jsx";
import { errorText, FieldSelect, FilterEditor, MAX_DASHBOARD_CHARTS, ResizeGrip, Section, TextField } from "./StudioControls.jsx";
import StudioFigure from "./StudioFigure.jsx";

function DashboardTile({ tile, filters, cross, theme, update, open, duplicate, remove, onCross, onReorder, setDrag }) {
  const [active, setActive] = useState(false);
  const [profile, setProfile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const outer = useRef(null);
  const source = tile.query.source;
  const needsProfile = Boolean(filters.length || cross);
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => { if (entry.isIntersecting) { setActive(true); observer.disconnect(); } }, { rootMargin: "240px" });
    observer.observe(outer.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (!active || !needsProfile || profile) return;
    const controller = new AbortController();
    getStudioSource(source, controller.signal).then((value) => { if (!controller.signal.aborted) setProfile(value); })
      .catch((err) => { if (!controller.signal.aborted) setError(errorText(err)); });
    return () => controller.abort();
  }, [source, active, needsProfile, profile]);
  const available = useMemo(() => new Set(profile?.columns.map((item) => item.name)), [profile]);
  const filtersHere = useMemo(() => filters.filter((filter) => available.has(filter.column)), [available, filters]);
  useEffect(() => {
    if (!active || (needsProfile && !profile)) return;
    const controller = new AbortController();
    setError("");
    const timer = setTimeout(() => renderStudioChart({
      ...tile.query, dashboard_filters: filtersHere, cross_filters: cross && available.has(cross.column) ? [cross] : []
    }, controller.signal).then((value) => { if (!controller.signal.aborted) setResult(value); })
      .catch((err) => { if (!controller.signal.aborted) setError(errorText(err)); }), needsProfile ? 120 : 0);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [active, needsProfile, filtersHere, available, cross, profile, tile.query]);
  return <article className="panel studio-tile" ref={outer} style={{ "--tile-span": tile.width, "--tile-height": tile.height + "px" }}
    onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); onReorder(tile.id); }}>
    <div className="studio-tile-title">
      <button type="button" className="icon-button" title="Drag to rearrange" aria-label={"Drag " + tile.title} draggable
        onDragStart={(event) => { event.dataTransfer.setData("text/plain", tile.id); setDrag(tile.id); }}><GripVertical size={17} /></button>
      <h3>{tile.title || "Visualization"}</h3>
      <button type="button" className="icon-button" title="Edit visualization" aria-label={"Edit " + tile.title} onClick={() => open(tile)}><Pencil size={14} /></button>
      <button type="button" className="icon-button" title="Duplicate" aria-label={"Duplicate " + tile.title} onClick={() => duplicate(tile)}><Copy size={14} /></button>
      <button type="button" className="icon-button" title="Remove from dashboard" aria-label={"Remove " + tile.title} onClick={() => remove(tile.id)}><X size={14} /></button>
    </div>
    {filters.length > 0 && <p className="studio-tile-note">{filtersHere.length} of {filters.length} shared filters match this chart’s fields.</p>}
    {error ? <div className="error-banner">{error}</div> : result
      ? <StudioFigure result={result} style={tile.style} height={tile.height} theme={theme} onCross={onCross} />
      : <div className="studio-chart-empty studio-tile-placeholder" role="status">Loading visualization…</div>}
    <div className="studio-tile-size">
      <FieldSelect label="Tile width" value={String(tile.width)} items={[3, 4, 6, 8, 9, 12].map((n) => [String(n), n + " of 12 columns"])}
        placeholder="" onChange={(width) => update(tile.id, { width: Number(width) })} />
      <span>{tile.height}px</span>
    </div>
    <ResizeGrip label={"Resize " + tile.title + " height"} orientation="horizontal" value={tile.height} update={(height) => update(tile.id, { height })} min={260} max={900} />
  </article>;
}

export default function StudioDashboard({ dashboard, setDashboard, saved, setSaved, profiles, open }) {
  const { theme, notify } = useWorkspace();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [cross, setCross] = useState(null);
  const drag = useRef("");
  const { charts, filters } = dashboard;
  const criteria = useMemo(() => [...filters.filter((item) => item.column && (
    item.op === "in" ? item.values.some((value) => value.trim()) : item.op === "between" ? item.value && item.end :
      ["missing", "present"].includes(item.op) || item.value !== ""
  ))].map((rule) => ({ ...rule, values: rule.values.map((value) => value.trim()).filter(Boolean) })), [filters]);
  const update = (id, change) => setDashboard({ ...dashboard, charts: charts.map((tile) => tile.id === id ? { ...tile, ...change } : tile) });

  function reorder(target) {
    const from = charts.findIndex((tile) => tile.id === drag.current);
    const to = charts.findIndex((tile) => tile.id === target);
    if (from === -1 || to === -1 || from === to) return;
    const ordered = [...charts];
    const [tile] = ordered.splice(from, 1);
    ordered.splice(to, 0, tile);
    setDashboard({ ...dashboard, charts: ordered });
    drag.current = "";
  }

  async function save() {
    setBusy(true); setError("");
    try { setSaved(await saveStudioDashboard(dashboard)); notify("Dashboard saved"); }
    catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  }

  async function removeDashboard() {
    if (!window.confirm("Delete this saved dashboard?")) return;
    setBusy(true);
    try {
      setSaved(await deleteStudioDashboard(dashboard.id));
      setDashboard({ id: crypto.randomUUID(), name: "Untitled dashboard", charts: [], filters: [] });
      setCross(null); notify("Dashboard deleted");
    } catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  }

  return <div className="studio-dashboard">
    <div className="studio-dashboard-header">
      <TextField label="Dashboard name" value={dashboard.name} onChange={(name) => setDashboard({ ...dashboard, name })} maxLength={100} />
      <FieldSelect label="Open saved dashboard" value={saved.some((item) => item.id === dashboard.id) ? dashboard.id : ""}
        items={saved.map((item) => [item.id, item.name])} placeholder="Select a dashboard" onChange={(id) => {
          const item = saved.find((item) => item.id === id);
          if (item) { setDashboard(item); setCross(null); }
        }} />
      <div className="studio-header-actions">
        <button type="button" className="button secondary" onClick={() => {
          setDashboard({ id: crypto.randomUUID(), name: "Untitled dashboard", charts: [], filters: [] }); setCross(null);
        }}><Plus size={14} /> New dashboard</button>
        <button type="button" className="button primary" onClick={save} disabled={busy || !dashboard.name.trim()}><Save size={14} /> Save dashboard</button>
        <button type="button" className="icon-button" aria-label="Export dashboard configuration" onClick={() =>
          downloadFile("dashboard.json", JSON.stringify(dashboard, null, 2), "application/json")}><Download size={16} /></button>
        {saved.some((item) => item.id === dashboard.id) && <button type="button" className="icon-button" disabled={busy}
          aria-label="Delete dashboard" onClick={removeDashboard}><Trash2 size={16} /></button>}
      </div>
    </div>
    {error && <div className="error-banner" role="alert">{error}</div>}
    <div className="studio-dashboard-content">
      <aside className="panel studio-dashboard-filters">
        <Section title="Shared filters" open>
          <p className="studio-muted">Filters apply to tiles with a matching field. Click a data point to filter by its category or X value.</p>
          <FilterEditor filters={filters} setFilters={(items) => setDashboard({ ...dashboard, filters: items })} profiles={profiles} max={12} />
          {cross && <button type="button" className="button secondary" onClick={() => setCross(null)}><Filter size={13} />
            {cross.column} = {cross.value} <X size={13} /></button>}
        </Section>
      </aside>
      <div className="studio-dashboard-grid">
        {!charts.length && <div className="studio-chart-empty panel"><BarChart3 size={25} />Add a chart from the builder to start this dashboard.</div>}
        {charts.map((tile) => <DashboardTile key={tile.id} {...{ tile, theme, update, open, cross }} filters={criteria}
          onReorder={reorder} setDrag={(id) => { drag.current = id; }}
          onCross={(column, value) => setCross({ column, value, op: "exact", logic: "and", end: "", values: [] })}
          remove={(id) => setDashboard({ ...dashboard, charts: charts.filter((item) => item.id !== id) })}
          duplicate={(item) => {
            if (charts.length >= MAX_DASHBOARD_CHARTS) { notify("This dashboard supports up to " + MAX_DASHBOARD_CHARTS + " visualizations"); return; }
            setDashboard({ ...dashboard, charts: [...charts, { ...structuredClone(item), id: crypto.randomUUID(), title: item.title + " (copy)" }] });
          }} />)}
      </div>
    </div>
  </div>;
}
