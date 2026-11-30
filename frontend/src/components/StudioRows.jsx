import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { FieldSelect, TextField } from "./StudioControls.jsx";

const number = (n) => n == null ? "—" : n.toLocaleString();
const show = (value) => value == null ? "—" : typeof value === "object" ? JSON.stringify(value) : String(value);

export default function StudioRows({ data, selection, select, profiles, search, setSearch, offset, setOffset, pending }) {
  const [scroll, setScroll] = useState(0);
  const preview = useRef(null);
  useEffect(() => { if (preview.current) preview.current.scrollTop = 0; setScroll(0); }, [offset, search]);
  const before = Math.max(0, Math.floor(scroll / 30) - 5);
  const after = Math.min(data?.rows.length || 0, before + 29);
  const chosen = new Set(selection.checked);
  const excluded = new Set(selection.excluded);
  const columnCount = (data?.columns.length || 0) + 2;

  function toggle(row, value) {
    if (selection.mode === "checked") {
      select({ ...selection, checked: value ? [...new Set([...selection.checked, row.id])] : selection.checked.filter((id) => id !== row.id),
        excluded: selection.excluded.filter((id) => id !== row.id) });
    } else select({ ...selection, excluded: value ? selection.excluded.filter((id) => id !== row.id) : [...new Set([...selection.excluded, row.id])] });
  }

  return <div className="studio-preview-body">
    <div className="studio-inline studio-row-tools">
      <label className="studio-search"><Search size={14} /><input value={search} aria-label="Search dataset rows" placeholder="Search matching rows…"
        onChange={(event) => { setOffset(0); setSearch(event.target.value); }} /></label>
      <FieldSelect label="Row selection" value={selection.mode} placeholder="" items={[
        ["all", "All matching rows"], ["checked", "Checked rows"], ["range", "Row index range"], ["top", "Top N"], ["bottom", "Bottom N"], ["sample", "Random sample"],
      ]} onChange={(mode) => select({ ...selection, mode, excluded: [] })} />
      <button type="button" className="button secondary" onClick={() => select({ ...selection, mode: "all", checked: [], excluded: [] })}>Select all matches</button>
      <button type="button" className="button secondary" onClick={() => select({ ...selection, mode: "checked", checked: [], excluded: [] })}>Deselect all</button>
      <label className="studio-check"><input type="checkbox" checked={selection.deduplicate} onChange={(event) => select({ ...selection, deduplicate: event.target.checked })} />Remove duplicates</label>
      <FieldSelect label="Missing values" value={selection.missing} placeholder="" items={[["keep", "Keep"], ["drop", "Drop incomplete"], ["zero", "Fill numeric with zero"]]}
        onChange={(missing) => select({ ...selection, missing })} />
    </div>
    {selection.mode === "range" && <div className="studio-inline">
      <TextField label="First row index" type="number" min="1" value={selection.first} onChange={(first) => select({ ...selection, first: Math.max(1, Number(first)) })} />
      <TextField label="Last row index" type="number" min="1" value={selection.last} onChange={(last) => select({ ...selection, last: Math.max(1, Number(last)) })} />
    </div>}
    {["top", "bottom", "sample"].includes(selection.mode) && <div className="studio-inline">
      <TextField label="Number of rows" type="number" min="1" max="100000" value={selection.n} onChange={(n) => select({ ...selection, n: Math.min(100000, Math.max(1, Number(n))) })} />
      {selection.mode === "sample" ? <TextField label="Random seed" type="number" min="0" value={selection.seed}
        onChange={(seed) => select({ ...selection, seed: Math.max(0, Math.min(2 ** 32 - 1, Number(seed))) })} />
        : <FieldSelect label="Rank by" value={selection.order_by} placeholder="Source row order" items={profiles.map((item) => item.name)}
          onChange={(order_by) => select({ ...selection, order_by })} />}
    </div>}
    {selection.excluded.length > 0 && <button className="button ghost" onClick={() => select({ ...selection, excluded: [] })}>
      Clear {selection.excluded.length} exclusions</button>}
    <div className="studio-spreadsheet data-grid" ref={preview} tabIndex={0} aria-label="Dataset rows"
      onScroll={(event) => setScroll(Math.floor(event.currentTarget.scrollTop / 30) * 30)}>
      {data && <table><thead><tr><th aria-label="Selected" /><th>Row</th>{data.columns.map((column) => <th scope="col" key={column}>{column}</th>)}</tr></thead>
        <tbody>{before > 0 && <tr aria-hidden="true"><td colSpan={columnCount} style={{ height: before * 30, padding: 0 }} /></tr>}
          {data.rows.slice(before, after).map((row) => {
            const selected = !excluded.has(row.id) && (selection.mode === "all" ||
              (selection.mode === "checked" ? chosen.has(row.id) : row.selected));
            return <tr key={row.id} data-selected={selected}>
              <td><input type="checkbox" aria-label={"Select row " + row.id} checked={selected} disabled={
                pending || (!["all", "checked"].includes(selection.mode) && !selected && !excluded.has(row.id))
                || (!selected && selection.mode === "checked" && chosen.size >= 10000)
                || (selected && selection.mode !== "checked" && excluded.size >= 10000)
              } onChange={(event) => toggle(row, event.target.checked)} /></td>
              <td>{row.id}</td>{data.columns.map((column) => <td key={column} title={show(row.values[column])}>{show(row.values[column])}</td>)}
            </tr>;
          })}
          {after < data.rows.length && <tr aria-hidden="true"><td colSpan={columnCount} style={{ height: (data.rows.length - after) * 30, padding: 0 }} /></tr>}
        </tbody></table>}
      {data?.rows.length === 0 && <p className="studio-muted">No rows match the current filters.</p>}
      {!data && pending && <p className="studio-muted" role="status">Loading rows…</p>}
    </div>
    <div className="studio-row-footer"><span>{number(data?.selected)} selected · {number(data?.eligible)} eligible · {number(data?.total)} source rows</span>
      <div className="studio-inline">
        <button className="icon-button" aria-label="Previous rows" disabled={pending || offset === 0} onClick={() => setOffset(Math.max(0, offset - 100))}><ChevronLeft size={16} /></button>
        <span>{data?.rows.length ? (offset + 1) + "–" + (offset + data.rows.length) : "0"}</span>
        <button className="icon-button" aria-label="Next rows" disabled={pending || !data || offset + 100 >= data.eligible} onClick={() => setOffset(offset + 100)}><ChevronRight size={16} /></button>
      </div></div>
  </div>;
}
