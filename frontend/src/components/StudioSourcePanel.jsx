import { useRef, useState } from "react";
import { Database, GripVertical, ListTree, Plus, Search, Upload, X } from "lucide-react";
import { uploadDataset } from "../api/client.js";
import { assignField, errorText, FieldSelect, roles, Section } from "./StudioControls.jsx";

const count = (n) => n == null ? "—" : n.toLocaleString();

function joinedColumns(left, right, join) {
  const occupied = new Set([...left, ...right]);
  const next = [...left];
  for (const column of right) {
    if (!left.includes(column)) next.push(column);
    else if (!(column === join.left_key && column === join.right_key)) {
      let name = column + "_right";
      while (occupied.has(name)) name += "_right";
      occupied.add(name);
      next.push(name);
    }
  }
  return next;
}

export default function StudioSourcePanel({ datasets, source, changeSource, metadata, fields, setFields, rememberDataset }) {
  const [search, setSearch] = useState("");
  const [draft, setDraft] = useState(source.joins || []);
  const [expand, setExpand] = useState(source.allow_expansion || false);
  const [role, setRole] = useState("x");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const picker = useRef(null);
  const base = datasets.find((item) => item.dataset_id === source.dataset_id);
  const columns = metadata?.columns || [];
  let previous = base?.column_names || [];
  const joins = draft.map((item) => {
    const choices = previous;
    const target = datasets.find((dataset) => dataset.dataset_id === item.right_id);
    if (target) previous = joinedColumns(previous, target.column_names, item);
    return { choices, target };
  });
  function update(index, key, value) {
    setDraft(draft.map((item, i) => i === index ? { ...item, [key]: value, ...(key === "right_id" ? { right_key: "" } : {}) } : item));
  }
  async function importTables(event) {
    const files = [...event.target.files];
    event.target.value = "";
    if (!files.length) return;
    setUploading(true);
    setUploadError("");
    const failures = [];
    for (const file of files) {
      try { rememberDataset(await uploadDataset(file, true)); }
      catch (error) { failures.push(file.name + " · " + errorText(error)); }
    }
    setUploadError(failures.join(" / "));
    setUploading(false);
  }
  return <>
    <FieldSelect label="Base dataset" value={source.dataset_id} items={datasets.map((item) => [item.dataset_id, item.filename])}
      placeholder="Choose a dataset" onChange={(dataset_id) => {
        setDraft([]); setExpand(false);
        if (dataset_id) changeSource({ dataset_id, joins: [], allow_expansion: false });
      }} />
    <button className="button secondary studio-add" type="button" disabled={uploading} onClick={() => picker.current.click()}>
      <Upload size={14} /> {uploading ? "Importing tables…" : "Import tables"}
    </button>
    <input ref={picker} type="file" hidden multiple aria-label="Choose Studio tables" accept=".csv,.xlsx,.xls,.json,.parquet" onChange={importTables} />
    {uploadError && <p className="error-banner" role="alert">{uploadError}</p>}
    <div className="studio-dimensions"><Database size={14} />{count(metadata?.rows)} rows <span>·</span> {count(metadata?.column_count)} columns</div>
    <Section title="Dataset relationships" open={draft.length > 0}>
      {draft.map((item, index) => <div className="studio-rule" key={index}>
        <div className="studio-rule-head"><span>Join {index + 1}</span><button className="icon-button" aria-label={"Remove join " + (index + 1)}
          onClick={() => setDraft(draft.filter((_, i) => i !== index))}><X size={14} /></button></div>
        <FieldSelect label="Right dataset" value={item.right_id} items={datasets.filter((dataset) => dataset.dataset_id !== source.dataset_id)
          .map((dataset) => [dataset.dataset_id, dataset.filename])} onChange={(id) => update(index, "right_id", id)} />
        <FieldSelect label="Left key" value={item.left_key} items={joins[index].choices} onChange={(value) => update(index, "left_key", value)} />
        <FieldSelect label="Right key" value={item.right_key} items={joins[index].target?.column_names || []} onChange={(value) => update(index, "right_key", value)} />
        <FieldSelect label="Join type" value={item.how} items={[["left", "Left join"], ["inner", "Inner join"]]} placeholder="" onChange={(value) => update(index, "how", value)} />
      </div>)}
      <label className="studio-check"><input type="checkbox" checked={expand} onChange={(event) => setExpand(event.target.checked)} />Allow matching right rows to expand the result</label>
      <div className="studio-inline">
        <button type="button" className="button secondary" disabled={datasets.length < 2 || draft.length === 8} onClick={() =>
          setDraft([...draft, { right_id: "", left_key: "", right_key: "", how: "left" }])}><Plus size={14} /> Add join</button>
        <button type="button" className="button primary" disabled={draft.some((item) => !item.right_id || !item.left_key || !item.right_key)}
          onClick={() => changeSource({ ...source, joins: draft, allow_expansion: expand })}>Apply joins</button>
      </div>
    </Section>
    <div className="studio-field-heading"><ListTree size={14} /><strong>Dataset fields</strong><span>{columns.length}</span></div>
    <label className="studio-search"><Search size={14} /><input aria-label="Search fields" value={search} placeholder="Find a field…" onChange={(event) => setSearch(event.target.value)} /></label>
    <FieldSelect label="Click fields to assign to" value={role} placeholder="" items={roles} onChange={setRole} />
    <div className="studio-fields">
      {columns.filter((item) => item.name.toLowerCase().includes(search.toLowerCase())).map((item) =>
        <button key={item.name} type="button" className="studio-field" draggable
          onDragStart={(event) => { event.dataTransfer.effectAllowed = "copy"; event.dataTransfer.setData("text/plain", item.name); }}
          onClick={() => setFields(assignField(fields, role, item.name))} title={item.name + " · " + item.dtype}>
          <GripVertical size={14} /><span>{item.name}</span><small>{item.geo || item.kind}</small>
        </button>)}
    </div>
  </>;
}
