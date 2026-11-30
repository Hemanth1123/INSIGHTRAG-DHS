import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Database, GitMerge, Plus } from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext.jsx";
import { createDatasetModel, uploadDataset } from "../api/client.js";
import { useDataset } from "../context/DatasetContext.jsx";

const fieldClass = "w-full rounded-md border border-line bg-panel2 px-3 py-2 text-sm";
const acceptedFiles = ".csv,.xlsx,.xls,.json,.parquet";

function ColumnField({ label, columns, value, onChange, disabled }) {
  return (
    <label className="block text-sm">
      {label}
      <select className={fieldClass} value={columns.includes(value) ? value : ""}
        onChange={(event) => onChange(event.target.value)} disabled={disabled}>
        <option value="">Select a column</option>
        {columns.map((column) => <option key={column} value={column}>{column}</option>)}
      </select>
    </label>
  );
}

function FileField({ label, multiple, disabled, onSelect }) {
  return (
    <label className="block text-sm">
      {label}
      <input type="file" accept={acceptedFiles} multiple={multiple} className={fieldClass}
        disabled={disabled} onChange={(event) => {
          const files = Array.from(event.target.files);
          event.target.value = "";
          if (files.length) onSelect(files);
        }} />
    </label>
  );
}

// Match the API's naming of duplicate columns so later joins can use them as keys.
function joinedColumns(left, { table, leftKey, rightKey }) {
  const occupied = new Set([...left, ...table.column_names]);
  const rightColumns = [];
  for (const column of table.column_names) {
    if (!left.includes(column)) {
      rightColumns.push(column);
    } else if (column !== leftKey || column !== rightKey) {
      let candidate = column + "_right";
      while (occupied.has(candidate)) candidate += "_right";
      occupied.add(candidate);
      rightColumns.push(candidate);
    }
  }
  return [...left, ...rightColumns];
}

export default function ModelPage() {
  const { dataset, datasets, setDataset } = useDataset();
  const { notify, setSession } = useWorkspace();
  const navigate = useNavigate();
  const [base, setBase] = useState(dataset);
  const [joins, setJoins] = useState([]);
  const [name, setName] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");

  let columns = base?.column_names || [];
  const steps = joins.map((join) => {
    const available = columns;
    const valid = Boolean(join.leftKey && join.rightKey && available.includes(join.leftKey)
      && join.table.column_names.includes(join.rightKey));
    columns = valid ? joinedColumns(available, join) : [];
    return { ...join, available, valid };
  });

  async function uploadTables(files, replaceBase = false) {
    setPending("Uploading tables…");
    setError("");
    const failures = [];
    for (const file of files) {
      try {
        const table = await uploadDataset(file, true);
        if (replaceBase) {
          setBase(table);
          setJoins((current) => current.map((join) => ({ ...join, leftKey: "" })));
        } else {
          setJoins((current) => [...current, { stepId: crypto.randomUUID(), table, leftKey: "", rightKey: "", how: "left" }]);
        }
      } catch (err) {
        const detail = err.response?.data?.detail;
        failures.push(file.name + (typeof detail === "string" ? " · " + detail : ""));
      }
    }
    if (failures.length) setError("Could not upload " + failures.join(", "));
    setPending("");
  }

  function updateJoin(index, change) {
    const changesKeys = "leftKey" in change || "rightKey" in change;
    setJoins((current) => current.map((join, i) => {
      if (i === index) return { ...join, ...change };
      if (i > index && changesKeys) return { ...join, leftKey: "" };
      return join;
    }));
  }

  function moveJoin(index, offset) {
    setJoins((current) => {
      const next = [...current];
      [next[index], next[index + offset]] = [next[index + offset], next[index]];
      const firstChanged = Math.min(index, index + offset);
      return next.map((join, i) => i >= firstChanged ? { ...join, leftKey: "" } : join);
    });
  }

  async function buildModel(event) {
    event.preventDefault();
    setPending("Joining tables…");
    setError("");
    try {
      const result = await createDatasetModel({
        left_id: base.dataset_id,
        joins: joins.map(({ table, leftKey, rightKey, how }) => ({
          right_id: table.dataset_id,
          left_key: leftKey,
          right_key: rightKey,
          how,
        })),
        name: name.trim() || "Joined dataset",
      });
      setDataset(result);
      setSession("default");
      notify("Model built");
      navigate("/dashboard");
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Could not join the tables.");
    } finally {
      setPending("");
    }
  }

  const busy = Boolean(pending);
  return (
    <section className="page-shell">
      <div className="page-heading"><div><h1>Data modeling</h1><p>Connect tables on shared keys. At least one key in each join must contain unique values.</p></div></div>
      <form className="space-y-4" onSubmit={buildModel}>
        <fieldset className="panel model-step space-y-3">
          <legend className="px-2 text-sm font-medium">Base table</legend>
          {base && <div className="model-link"><Database size={16} />{base.filename} · {base.rows.toLocaleString()} rows</div>}
          {datasets.length > 0 && <label className="plot-field"><span>Choose a workspace dataset</span>
            <select value={base?.dataset_id ?? ""} disabled={busy} onChange={(event) => {
              const source = datasets.find((item) => item.dataset_id === event.target.value);
              if (source) { setBase(source); setJoins((current) => current.map((join) => ({ ...join, leftKey: "" }))); }
            }}><option value="">Select base dataset</option>{datasets.map((item) => <option key={item.dataset_id} value={item.dataset_id}>{item.filename}</option>)}</select></label>}
          <FileField label={base ? "Replace base table" : "Upload base table"} disabled={busy}
            onSelect={(files) => uploadTables(files, true)} />
        </fieldset>
        <div className="panel model-step space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold"><Plus size={15} className="text-amber-400" /> Add tables</div>
          <FileField label="Upload files (multiple supported)" multiple disabled={busy} onSelect={uploadTables} />
          {datasets.some((item) => item.dataset_id !== base?.dataset_id) && <label className="plot-field"><span>Add a workspace dataset</span>
            <select value="" disabled={busy} onChange={(event) => {
              const table = datasets.find((item) => item.dataset_id === event.target.value);
              if (table) setJoins((current) => [...current, { stepId: crypto.randomUUID(), table, leftKey: "", rightKey: "", how: "left" }]);
            }}><option value="">Select a dataset</option>{datasets.filter((item) => item.dataset_id !== base?.dataset_id)
              .map((item) => <option value={item.dataset_id} key={item.dataset_id}>{item.filename}</option>)}</select></label>}
        </div>
        {steps.map(({ table, stepId, leftKey, rightKey, how, available, valid }, index) => (
          <fieldset className="panel model-step space-y-3" key={stepId}>
            <legend className="px-2 text-sm font-medium">Join {index + 1}</legend>
            {valid && <div className="model-link"><GitMerge size={15} />{leftKey} → {rightKey}</div>}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="break-all text-sm">{table.filename} · {table.rows.toLocaleString()} rows</p>
              <div className="flex gap-3 text-sm text-ink-300">
                <button type="button" disabled={busy || index === 0} className="disabled:opacity-40"
                  onClick={() => moveJoin(index, -1)}>Move up</button>
                <button type="button" disabled={busy || index === joins.length - 1} className="disabled:opacity-40"
                  onClick={() => moveJoin(index, 1)}>Move down</button>
                <button type="button" disabled={busy}
                  onClick={() => setJoins((current) => current
                    .filter((_, i) => i !== index)
                    .map((join, i) => i >= index ? { ...join, leftKey: "" } : join))}>Remove</button>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <ColumnField label="Key from earlier tables" columns={available} value={leftKey}
                onChange={(value) => updateJoin(index, {
                  leftKey: value,
                  rightKey: rightKey || (table.column_names.includes(value) ? value : ""),
                })} disabled={busy || !available.length} />
              <ColumnField label="Key from this table" columns={table.column_names} value={rightKey}
                onChange={(value) => updateJoin(index, { rightKey: value })} disabled={busy} />
              <label className="block text-sm">
                Join type
                <select className={fieldClass} value={how} disabled={busy}
                  onChange={(event) => updateJoin(index, { how: event.target.value })}>
                  <option value="left">Left · keep earlier rows</option>
                  <option value="inner">Inner · keep matches only</option>
                </select>
              </label>
            </div>
          </fieldset>
        ))}
        <label className="block text-sm">
          Dataset name
          <input className={fieldClass} value={name} maxLength={120} placeholder="Joined dataset"
            onChange={(event) => setName(event.target.value)} disabled={busy} />
        </label>
        {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
        <button type="submit" disabled={!base || !joins.length || steps.some((step) => !step.valid) || busy}
          className="button primary">
          {pending || "Build model and open dashboard"}
        </button>
      </form>
    </section>
  );
}
