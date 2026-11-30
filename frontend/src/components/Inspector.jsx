import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Braces, Database, Fingerprint, Hash, PanelRightClose, Text } from "lucide-react";
import { useDataset } from "../context/DatasetContext.jsx";
import { useWorkspace } from "../context/WorkspaceContext.jsx";
import { getCleaningReport, getDatasetMetadata } from "../api/client.js";

const tabs = ["Overview", "Schema", "Evidence"];
const number = (value) => typeof value === "number" ? value.toLocaleString() : "—";
const statusLabel = { verified: "Verified", interpreted: "Assumption used", contextual: "Contextual", unresolved: "Unresolved" };

export default function Inspector({ onClose }) {
  const { dataset, eda } = useDataset();
  const { evidence } = useWorkspace();
  const [tab, setTab] = useState("Overview");
  const [loaded, setLoaded] = useState(null);
  const id = dataset?.dataset_id;
  const details = loaded?.id === id ? loaded : null;
  const current = evidence?.datasetId === id ? evidence : null;
  useEffect(() => {
    if (!id || tab !== "Schema") return;
    const controller = new AbortController();
    Promise.allSettled([getCleaningReport(id, controller.signal), getDatasetMetadata(id, controller.signal)])
      .then(([quality, metadata]) => {
        if (!controller.signal.aborted) setLoaded({
          id, quality: quality.value, metadata: metadata.value, unavailable: quality.status === "rejected",
        });
      });
    return () => controller.abort();
  }, [id, tab]);

  return <div className="inspector-inner">
    <div className="inspector-heading"><Braces size={16} /><h2>Context</h2>
      <button className="icon-button" aria-label="Close context" onClick={onClose}><PanelRightClose size={16} /></button></div>
    <div className="inspector-tabs" role="tablist" aria-label="Context sections">
      {tabs.map((item) => <button key={item} role="tab" aria-selected={tab === item} onClick={() => setTab(item)}>{item}</button>)}
    </div>
    <div className="inspector-body" role="tabpanel" aria-label={tab}>
      {!dataset ? <>
        <div className="context-section"><h3>Active dataset</h3>
          <div className="context-empty"><span className="context-empty-icon"><Database size={20} strokeWidth={1.5} /></span>
            <strong>No dataset selected</strong><p>Import a dataset to inspect its schema, quality, and analysis context.</p></div>
        </div>
        <div className="context-section"><h3>Workspace details</h3><dl>
          <div className="definition-row"><dt>Scope</dt><dd>Personal workspace</dd></div>
          <div className="definition-row"><dt>Accepted formats</dt><dd>CSV, Excel, JSON, Parquet</dd></div>
        </dl></div>
      </> : tab === "Overview" ? <>
        <div className="context-section"><h3>Active dataset</h3>
          <Link className="dataset-token" to="/datasets"><Database size={18} /><span className="min-w-0 flex-1"><strong>{dataset.filename}</strong><small>Open dataset</small></span><ArrowUpRight size={13} /></Link>
        </div>
        <div className="context-section"><h3>Dataset details</h3><dl>
          <div className="definition-row"><dt>Rows</dt><dd>{number(dataset.rows)}</dd></div>
          <div className="definition-row"><dt>Columns</dt><dd>{number(dataset.columns)}</dd></div>
          <div className="definition-row"><dt>Missing values</dt><dd>{eda?.summary?.missing_values_total == null
            ? <button className="text-amber-400" onClick={() => setTab("Schema")}>View schema</button>
            : number(eda.summary.missing_values_total)}</dd></div>
        </dl></div>
        {current && <div className="context-section"><h3>Current conversation</h3><p className="break-words text-xs text-ink-300">{current.question}</p>
          <button className="button ghost -ml-2 mt-1" onClick={() => setTab("Evidence")}>Inspect evidence <ArrowUpRight size={12} /></button></div>}
      </> : tab === "Schema" ? <>
        <div className="context-section"><h3>Fields · {number(dataset.columns)}</h3>
          {dataset.column_names?.map((column) => {
            const type = dataset.dtypes?.[column] || "unknown";
            const Icon = /int|float|decimal/i.test(type) ? Hash : Text;
            return <div className="schema-row" key={column}><Icon size={13} /><span title={column}>{column}</span><code>{type}</code></div>;
          })}
        </div>
        <div className="context-section"><h3>Data quality</h3>
          {details?.quality ? <dl><div className="definition-row"><dt>Duplicate rows</dt><dd>{number(details.quality.duplicate_rows)}</dd></div>
            <div className="definition-row"><dt>Fields with missing values</dt><dd>{Object.values(details.quality.missing_values).filter(Boolean).length}</dd></div></dl>
            : <p className="text-xs text-ink-500">{details?.unavailable ? "Quality report unavailable." : "Loading quality report…"}</p>}
        </div>
        {details?.metadata?.related?.length > 0 && <div className="context-section"><h3>Connected datasets</h3>
          {details.metadata.related.map((item) => <div className="schema-row" key={item.dataset_id}><Database size={13} /><span>{item.filename}</span></div>)}
        </div>}
      </> : current ? <>
        <div className="context-section"><h3>Conversation memory</h3><p className="text-xs leading-relaxed text-ink-300">{current.question}</p>
          {current.evidence?.operation?.parent_turn && <p className="text-xs text-ink-500 mt-2">Reused a previous calculation in this conversation.</p>}</div>
        <div className="context-section"><h3>Verification</h3>
          <dl>{Object.entries({
            Status: statusLabel[current.evidence?.status],
            Engine: { pandas: "Pandas", dataset_metadata: "Dataset metadata" }[current.evidence?.engine],
            Dataset: current.evidence?.dataset_id,
            Operation: current.evidence?.operation?.kind,
            Measure: current.evidence?.operation?.target,
            "Grouped by": current.evidence?.operation?.group,
            "Rows considered": current.evidence?.rows_considered,
            Filters: current.evidence?.operation?.filters?.map(({ column, op, value }) => [column, op, value].join(" ")).join(", "),
          }).filter(([, value]) => value !== undefined && value !== null && value !== "").map(([label, value]) =>
            <div className="definition-row" key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        </div>
        {current.sources?.length > 0 && <div className="context-section"><h3>Data sources</h3>
          {current.sources.map((source, index) => <details key={index} className="text-xs py-2"><summary>Dataset source {index + 1}</summary>
            <p className="break-words whitespace-pre-wrap text-ink-300 mt-2">{source}</p></details>)}</div>}
      </> : <div className="context-empty"><span className="context-empty-icon"><Fingerprint size={20} /></span>
        <strong>No analysis selected</strong><p>Ask the AI analyst a question to see the operation and its sources.</p></div>}
    </div>
  </div>;
}
