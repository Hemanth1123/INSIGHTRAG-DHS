import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Database, Download, GitMerge, Plus, Search, Trash2 } from "lucide-react";
import { deleteDataset, getCleaningReport, getColumnProfile, getDatasetMetadata, getDatasetPreview } from "../api/client.js";
import { useDataset } from "../context/DatasetContext.jsx";
import { useWorkspace } from "../context/WorkspaceContext.jsx";
import { downloadCsv } from "../utils/export.js";

const PAGE = 100;
const ROW = 35;
const cellText = (value) => value == null ? "—" : typeof value === "object" ? JSON.stringify(value) : String(value);
const number = (value) => value == null ? "—" : value.toLocaleString(undefined, { maximumFractionDigits: 4 });

function PreviewGrid({ data, order, onSort }) {
  const [scroll, setScroll] = useState(0);
  const from = Math.max(0, Math.floor(scroll / ROW) - 4);
  const to = Math.min(data.rows.length, from + 22);
  return <div className="data-grid" style={{ maxHeight: 420 }} onScroll={(event) => {
    const next = Math.floor(event.currentTarget.scrollTop / ROW) * ROW;
    setScroll((current) => current === next ? current : next);
  }} tabIndex={0} aria-label="Scrollable dataset preview">
    <table style={{ tableLayout: "fixed", minWidth: Math.max(280, data.columns.length * 145) }}>
      <thead><tr>{data.columns.map((column) => <th key={column} scope="col"
        aria-sort={order.column === column ? order.descending ? "descending" : "ascending" : undefined}>
        <button className="inline-flex items-center gap-2" onClick={() => onSort(column)}>{column}
          {order.column === column && (order.descending ? <ArrowDown size={12} /> : <ArrowUp size={12} />)}
        </button></th>)}</tr></thead>
      <tbody>
        {from > 0 && <tr aria-hidden="true"><td colSpan={data.columns.length} style={{ height: from * ROW, padding: 0, border: 0 }} /></tr>}
        {data.rows.slice(from, to).map((row, index) => <tr key={from + index}>{data.columns.map((column) =>
          <td key={column} title={cellText(row[column])}>{cellText(row[column])}</td>)}</tr>)}
        {to < data.rows.length && <tr aria-hidden="true"><td colSpan={data.columns.length} style={{ height: (data.rows.length - to) * ROW, padding: 0, border: 0 }} /></tr>}
      </tbody>
    </table>
    {!data.rows.length && <p className="p-5 text-center text-xs text-ink-500">No rows match your search.</p>}
  </div>;
}

function Quality({ dataset, datasets, comparison }) {
  const [quality, setQuality] = useState(null);
  const [otherQuality, setOtherQuality] = useState(null);
  const [chosen, setChosen] = useState("");
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");
  const [compareId, setCompareId] = useState("");
  const other = datasets.find((item) => item.dataset_id === compareId);
  useEffect(() => {
    const controller = new AbortController();
    getCleaningReport(dataset.dataset_id, controller.signal).then(setQuality).catch(() => {
      if (!controller.signal.aborted) setError("The quality report could not be loaded.");
    });
    return () => controller.abort();
  }, [dataset.dataset_id]);
  useEffect(() => {
    if (!compareId) return;
    const controller = new AbortController();
    getCleaningReport(compareId, controller.signal).then(setOtherQuality).catch(() => {
      if (!controller.signal.aborted) setError("The comparison dataset is unavailable.");
    });
    return () => controller.abort();
  }, [compareId]);
  useEffect(() => {
    if (!chosen) return;
    const controller = new AbortController();
    getColumnProfile(dataset.dataset_id, chosen, controller.signal).then(setProfile).catch(() => {
      if (!controller.signal.aborted) setError("This column could not be profiled.");
    });
    return () => controller.abort();
  }, [dataset.dataset_id, chosen]);
  const missingCount = (report) => report && Object.values(report.missing_values).reduce((total, count) => total + count, 0);

  return <div className="space-y-4">
    {error && <div className="error-banner" role="alert">{error}</div>}
    {comparison ? <div className="panel p-4">
      <label className="block text-xs text-ink-300">Compare with
        <select className="ml-2" value={compareId} onChange={(event) => { setOtherQuality(null); setError(""); setCompareId(event.target.value); }}>
          <option value="">Select a dataset</option>
          {datasets.filter((item) => item.dataset_id !== dataset.dataset_id).map((item) =>
            <option key={item.dataset_id} value={item.dataset_id}>{item.filename}</option>)}
        </select>
      </label>
      {other && <div className="data-grid mt-4"><table><thead><tr><th>Metric</th><th>{dataset.filename}</th><th>{other.filename}</th></tr></thead>
        <tbody>{[
          ["Rows", dataset.rows, other.rows], ["Columns", dataset.columns, other.columns],
          ["Duplicate rows", quality?.duplicate_rows, otherQuality?.duplicate_rows],
          ["Missing values", missingCount(quality), missingCount(otherQuality)],
        ].map(([label, a, b]) => <tr key={label}><td>{label}</td><td>{number(a)}</td><td>{number(b)}</td></tr>)}</tbody>
      </table></div>}
      {!other && datasets.length <= 1 && <p className="mt-3 text-xs text-ink-500">Import a second dataset to compare.</p>}
    </div> : <>
      <div className="panel p-4">
        <h2 className="font-semibold text-sm">Dataset health</h2>
        {quality ? <dl className="mt-2">
          <div className="definition-row"><dt>Missing values</dt><dd>{number(missingCount(quality))}</dd></div>
          <div className="definition-row"><dt>Duplicate rows</dt><dd>{number(quality.duplicate_rows)}</dd></div>
          <div className="definition-row"><dt>Memory footprint</dt><dd>{number(quality.memory_usage_mb)} MB</dd></div>
        </dl> : !error && <p className="text-xs text-ink-500 mt-2" role="status">Computing quality report…</p>}
        {quality && <div className="mt-3 space-y-2">{Object.entries(quality.missing_percent).filter(([, value]) => value > 0)
          .sort((a, b) => b[1] - a[1]).map(([column, percent]) => <div key={column}>
            <div className="flex justify-between text-xs mb-1"><span>{column}</span><span>{number(percent)}%</span></div>
            <div className="meter"><span style={{ width: percent + "%" }} /></div></div>)}</div>}
      </div>
      <div className="panel p-4">
        <label className="block text-xs text-ink-300">Column statistics
          <select className="ml-2" value={chosen} onChange={(event) => { setProfile(null); setError(""); setChosen(event.target.value); }}><option value="">Choose a field</option>
            {dataset.column_names.map((column) => <option key={column}>{column}</option>)}</select></label>
        {profile && <dl className="mt-2">{Object.entries(profile).map(([label, value]) => <div className="definition-row" key={label}><dt>{label}</dt><dd>{number(value)}</dd></div>)}</dl>}
      </div>
    </>}
  </div>;
}

function Relationships({ id }) {
  const [metadata, setMetadata] = useState(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    getDatasetMetadata(id, controller.signal).then(setMetadata).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [id]);
  const label = (id) => metadata?.related.find((item) => item.dataset_id === id)?.filename || "Unavailable table";
  if (error) return <div className="error-banner">Relationships could not be loaded.</div>;
  if (!metadata) return <p role="status" className="text-xs text-ink-500">Loading relationships…</p>;
  if (!metadata.relationships.length) return <div className="context-empty"><strong>No connected tables</strong>
    <p>Join another dataset to see its relationship here.</p><Link to="/model" className="button secondary mt-3">Data modeling</Link></div>;
  return <div className="model-stack">{metadata.relationships.map((item, index) => <div className="panel model-step" key={index}>
    <div className="model-link">{index ? <GitMerge size={16} /> : <Database size={16} />}{label(item.base_id || item.right_id)}</div>
    {item.left_key && <p className="text-xs text-ink-300 px-2">{item.left_key} → {item.right_key} · {item.how} join</p>}
  </div>)}</div>;
}

function DatasetWorkspace({ dataset, datasets, initialTab }) {
  const [tab, setTab] = useState(initialTab);
  const [search, setSearch] = useState("");
  const [order, setOrder] = useState({ column: "", descending: false });
  const [page, setPage] = useState(0);
  const [preview, setPreview] = useState(dataset.preview ? { rows: dataset.preview, columns: dataset.column_names, total: dataset.rows } : null);
  const [pending, setPending] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    if (tab !== "Preview") return;
    const controller = new AbortController();
    setPending(true);
    setError("");
    const timer = setTimeout(() => {
      getDatasetPreview(dataset.dataset_id, { offset: page * PAGE, limit: PAGE, search, sort: order.column, descending: order.descending }, controller.signal)
        .then((value) => { if (!controller.signal.aborted) setPreview(value); })
        .catch((err) => { if (!controller.signal.aborted) setError(err.response?.data?.detail || "Preview could not be loaded."); })
        .finally(() => { if (!controller.signal.aborted) setPending(false); });
    }, search ? 170 : 0);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [dataset.dataset_id, tab, page, search, order]);
  return <>
    <div className="inspector-tabs mb-4 px-0" role="tablist" aria-label="Dataset tools">
      {["Preview", "Quality", "Relationships", "Compare"].map((value) => <button key={value} role="tab" aria-selected={value === tab} onClick={() => setTab(value)}>{value}</button>)}
    </div>
    {tab === "Preview" ? <>
      <div className="flex flex-wrap gap-2 mb-3 items-center">
        <label className="field flex items-center gap-2 text-xs flex-1 min-w-[130px]"><Search size={14} /><input className="bg-transparent min-w-0 w-full outline-none"
          placeholder="Search values…" aria-label="Search dataset rows" value={search} onChange={(event) => { setPage(0); setSearch(event.target.value); }} /></label>
        <button className="button secondary" disabled={!preview?.rows.length || pending} onClick={() => downloadCsv(dataset.filename + "-preview.csv", preview.columns, preview.rows)}><Download size={14} /> Export page</button>
      </div>
      {pending && <p role="status" className="text-xs text-ink-500 mb-2">Loading rows…</p>}
      {error && <p role="alert" className="error-banner">{error}</p>}
      {preview && !error && <><PreviewGrid key={page + "|" + search + "|" + order.column + "|" + order.descending} data={preview} order={order}
        onSort={(column) => { setPage(0); setOrder((current) => ({ column, descending: current.column === column && !current.descending })); }} />
        <div className="flex items-center justify-between py-3 text-xs text-ink-500">
          <span>{preview.total ? number(page * PAGE + 1) + "–" + number(page * PAGE + preview.rows.length) + " of " + number(preview.total) : "0 rows"}</span>
          <div className="flex gap-2"><button className="icon-button" aria-label="Previous rows" disabled={page === 0 || pending} onClick={() => setPage(page - 1)}><ArrowLeft size={15} /></button>
            <button className="icon-button" aria-label="Next rows" disabled={(page + 1) * PAGE >= preview.total || pending} onClick={() => setPage(page + 1)}><ArrowRight size={15} /></button></div>
        </div></>}
    </> : tab === "Relationships" ? <Relationships id={dataset.dataset_id} /> : <Quality key={tab} dataset={dataset} datasets={datasets} comparison={tab === "Compare"} />}
  </>;
}

export default function DatasetsPage() {
  const { dataset, datasets, setDataset, forgetDataset } = useDataset();
  const { notify, setSession, clearDatasetWorkspace } = useWorkspace();
  const [params] = useSearchParams();
  const initialTab = params.get("view") === "compare" ? "Compare" : "Preview";
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  async function remove() {
    if (!dataset || deleting || !window.confirm("Delete " + dataset.filename + " and its stored analyses?")) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await deleteDataset(dataset.dataset_id);
      forgetDataset(dataset.dataset_id);
      clearDatasetWorkspace(dataset.dataset_id);
      setSession("default");
      notify("Dataset deleted");
    } catch (err) { setDeleteError(err.response?.data?.detail || "The dataset could not be deleted."); }
    finally { setDeleting(false); }
  }
  return <div className="page-shell">
    <div className="page-heading"><div><h1>Datasets</h1><p>Inspect, compare, and connect your workspace data.</p></div>
      <Link className="button primary" to="/"><Plus size={15} /> Import dataset</Link></div>
    {deleteError && <div className="error-banner mb-3" role="alert">{deleteError}</div>}
    {dataset ? <>
      <div className="panel dataset-toolbar mb-4"><Database size={17} className="text-amber-400" />
        <select className="dataset-menu flex-1 text-xs" aria-label="Active dataset" value={dataset.dataset_id}
          disabled={deleting} onChange={(event) => { setDataset(datasets.find((item) => item.dataset_id === event.target.value)); setSession("default"); setDeleteError(""); }}>
          {(datasets.length ? datasets : [dataset]).map((item) => <option value={item.dataset_id} key={item.dataset_id}>{item.filename}</option>)}
        </select><Link to="/dashboard" className="button secondary">Dashboard</Link><Link to="/model" className="button secondary">Connect</Link>
        <button type="button" className="icon-button" aria-label="Delete dataset" title="Delete dataset" disabled={deleting} onClick={remove}><Trash2 size={15} /></button></div>
      <DatasetWorkspace key={dataset.dataset_id + initialTab} dataset={dataset} datasets={datasets} initialTab={initialTab} />
    </> : <div className="context-empty"><span className="context-empty-icon"><Database size={22} /></span><strong>No active dataset</strong>
      {datasets.length ? <div className="mt-3 flex flex-wrap gap-2 justify-center">{datasets.map((item) => <button className="button secondary" key={item.dataset_id} onClick={() => setDataset(item)}>{item.filename}</button>)}</div>
        : <p>Import a file to see its data and column statistics.</p>}</div>}
  </div>;
}
