import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Plus, X } from "lucide-react";

export const MAX_DASHBOARD_CHARTS = 64;

export const aggregations = [
  ["none", "No aggregation"], ["sum", "Sum"], ["mean", "Average"], ["count", "Count nonblank"],
  ["nunique", "Distinct count"], ["min", "Minimum"], ["max", "Maximum"], ["median", "Median"],
  ["std", "Standard deviation"], ["var", "Variance"], ["percentile", "Percentile"], ["percent_total", "% of total"],
  ["running_total", "Running total"], ["cumulative_average", "Cumulative average"],
];
export const roles = [
  ["x", "X axis"], ["y", "Y measures"], ["secondary", "Secondary Y"], ["values", "Values"],
  ["legend", "Legend"], ["color", "Color"], ["size", "Size"], ["group", "Group by"],
  ["tooltip", "Tooltips"], ["facet_row", "Facet rows"], ["facet_col", "Facet columns"],
  ["z", "Z / upper / error"], ["open", "Open"], ["high", "High"], ["low", "Low"], ["close", "Close"],
  ["latitude", "Latitude"], ["longitude", "Longitude"], ["location", "Country / ISO-3"],
  ["target", "Target / end"], ["frame", "Animation frame"],
];
const filterOperators = [
  ["eq", "Equals"], ["ne", "Not equal"], ["gt", "Greater than"], ["ge", "At least"], ["lt", "Less than"],
  ["le", "At most"], ["between", "Between"], ["in", "One of"], ["contains", "Contains"], ["not_contains", "Does not contain"],
  ["missing", "Is missing"], ["present", "Is present"],
];

export function errorText(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join(" ");
  return error?.message || "The request failed.";
}

export function Section({ title, children, open = false }) {
  return <details className="studio-section" open={open || undefined}>
    <summary><ChevronRight size={13} />{title}</summary>
    <div className="studio-section-body">{children}</div>
  </details>;
}

export function FieldSelect({ label, value, items, onChange, placeholder = "Choose a field", disabled }) {
  return <label className="studio-label"><span>{label}</span>
    <select aria-label={label} value={value ?? ""} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
      {placeholder && <option value="">{placeholder}</option>}
      {items.map((item) => {
        const [key, title] = Array.isArray(item) ? item : [item, item];
        return <option key={key} value={key}>{title}</option>;
      })}
    </select>
  </label>;
}

export function TextField({ label, value, onChange, type = "text", ...options }) {
  return <label className="studio-label"><span>{label}</span>
    <input className="field" aria-label={label} {...options} value={value ?? ""} type={type}
      onChange={(event) => onChange(event.target.value)} />
  </label>;
}

function roleValue(fields, role) {
  if (role === "y" || role === "secondary") return fields[role]?.map((item) => item.column) || [];
  if (role === "tooltip") return fields.tooltip || [];
  return fields[role] ? [fields[role]] : [];
}

export function assignField(fields, role, column) {
  if (!column) return fields;
  if (role === "y" || role === "secondary") {
    const existing = fields[role] || [];
    if (existing.some((item) => item.column === column) || existing.length >= (role === "y" ? 8 : 4)) return fields;
    return { ...fields, [role]: [...existing, { column, aggregate: "none", percentile: 90 }] };
  }
  if (role === "tooltip") return { ...fields, tooltip: [...new Set([...(fields.tooltip || []), column])].slice(0, 8) };
  return { ...fields, [role]: column };
}

function discardField(fields, role, column) {
  if (role === "y" || role === "secondary") return { ...fields, [role]: fields[role].filter((item) => item.column !== column) };
  if (role === "tooltip") return { ...fields, tooltip: fields.tooltip.filter((item) => item !== column) };
  return { ...fields, [role]: "" };
}

function RoleSlot({ role, label, fields, profiles, setFields }) {
  const values = roleValue(fields, role);
  const multiple = ["y", "secondary", "tooltip"].includes(role);
  return <div className="studio-role" onDragOver={(event) => { if (event.dataTransfer.types.includes("text/plain")) event.preventDefault(); }}
    onDrop={(event) => {
      event.preventDefault();
      const column = event.dataTransfer.getData("text/plain");
      if (profiles.some((item) => item.name === column)) setFields(assignField(fields, role, column));
    }}>
    <FieldSelect label={label} value={multiple ? "" : values[0]} placeholder={multiple ? "Drop or add field" : "Drop or choose"}
      items={profiles.map((item) => [item.name, item.name + " · " + item.kind])}
      onChange={(column) => setFields(column ? assignField(fields, role, column) : discardField(fields, role, values[0]))} />
    {multiple && values.length > 0 && <div className="studio-role-chips">
      {values.map((column) => <span key={column}>{column}<button type="button" className="icon-button" aria-label={"Remove " + column + " from " + label}
        onClick={() => setFields(discardField(fields, role, column))}><X size={12} /></button></span>)}</div>}
  </div>;
}

export function Bindings({ fields, profiles, setFields }) {
  return <>
    <Section title="Axes and measures" open>{roles.slice(0, 4).map(([role, label]) =>
      <RoleSlot key={role} {...{ role, label, fields, profiles, setFields }} />)}</Section>
    <Section title="Grouping, tooltips, and facets">{roles.slice(4, 11).map(([role, label]) =>
      <RoleSlot key={role} {...{ role, label, fields, profiles, setFields }} />)}</Section>
    <Section title="Specialized inputs">{roles.slice(11).map(([role, label]) =>
      <RoleSlot key={role} {...{ role, label, fields, profiles, setFields }} />)}</Section>
    <Section title="Aggregation" open>{["y", "secondary"].flatMap((role) => (fields[role] || []).map((measure, index) => {
      const update = (value) => setFields({ ...fields, [role]: fields[role].map((item, i) => i === index ? { ...item, ...value } : item) });
      const profile = profiles.find((item) => item.name === measure.column);
      return <div key={role + measure.column} className="studio-rule">
        <FieldSelect label={measure.column + (role === "secondary" ? " (secondary)" : "")} value={measure.aggregate}
          items={profile?.kind === "numeric" ? aggregations : aggregations.filter(([key]) => ["none", "count", "nunique"].includes(key))}
          onChange={(aggregate) => update({ aggregate })} />
        {measure.aggregate === "percentile" && <TextField label="Percentile" type="number" min="0" max="100" value={measure.percentile}
          onChange={(v) => update({ percentile: Number(v) })} />}
      </div>;
    }))}</Section>
  </>;
}

export function FilterEditor({ filters, setFilters, profiles, max = 24 }) {
  const update = (index, change) => setFilters(filters.map((rule, i) => i === index ? { ...rule, ...change } : rule));
  return <>
    {filters.map((rule, index) => {
      const meta = profiles.find((item) => item.name === rule.column);
      return <div className="studio-rule" key={index}>
        <div className="studio-rule-head">
          {index > 0 ? <FieldSelect label="Combine" value={rule.logic} placeholder="" items={[["and", "AND"], ["or", "OR"]]}
            onChange={(logic) => update(index, { logic })} /> : <span>First condition</span>}
          <button className="icon-button" type="button" aria-label={"Remove filter " + (index + 1)} onClick={() => setFilters(filters.filter((_, i) => index !== i))}><X size={14} /></button>
        </div>
        <FieldSelect label="Filter field" value={rule.column} items={profiles.map((item) => item.name)} onChange={(column) => update(index, { column, value: "", end: "", values: [] })} />
        <FieldSelect label="Operator" value={rule.op} items={filterOperators} placeholder="" onChange={(op) => update(index, { op })} />
        {rule.op === "in" ? <>
          <TextField label="Values separated by commas" value={rule.values.join(",")} onChange={(value) => update(index, { values: value.split(",") })} />
          {!!meta?.examples?.length && <div className="studio-inline-chips">{meta.examples.map((value) => {
            const selected = rule.values.includes(value);
            return <button type="button" className="status-pill" aria-pressed={selected} key={value}
              onClick={() => update(index, { values: selected ? rule.values.filter((item) => item !== value) : [...rule.values, value] })}>{value}</button>;
          })}</div>}
        </> : !["missing", "present"].includes(rule.op) && <>
          <TextField label={rule.op === "between" ? "From" : "Value"} value={rule.value}
            type={meta?.kind === "datetime" && rule.op === "between" ? "date" : "text"} onChange={(value) => update(index, { value })} />
          {rule.op === "between" && <TextField label="To" value={rule.end} type={meta?.kind === "datetime" ? "date" : "text"}
            onChange={(end) => update(index, { end })} />}
        </>}
      </div>;
    })}
    <button className="button secondary studio-add" type="button" disabled={!profiles.length || filters.length >= max}
      onClick={() => setFilters([...filters, { column: "", op: "eq", value: "", end: "", values: [], logic: "and" }])}><Plus size={14} /> Add filter</button>
  </>;
}

export const initialStyle = {
  title: "", subtitle: "", xTitle: "", yTitle: "", secondaryTitle: "", palette: "iris", background: "",
  font: "Inter Variable", fontSize: 12, legend: true, legendPosition: "top", labels: false, grid: true,
  xScale: "linear", yScale: "linear", number: "", reference: "", trend: false, height: 450, width: "", animation: true,
};

export const palettes = {
  iris: ["#9281fb", "#59c2d3", "#e48abb", "#8cbf80", "#f1a579", "#7e9bee"],
  marine: ["#3d79cf", "#1ea598", "#5976dc", "#84bad8", "#6bcece", "#aac2f4"],
  ember: ["#ab526c", "#ec985f", "#f1bb73", "#9c78c2", "#dc7296", "#a56f48"],
  graphite: ["#5e77ca", "#98a5d6", "#59617c", "#779aa5", "#a1a4b2", "#7477a0"],
};

export function FormatEditor({ style, setStyle, orientation, setOrientation }) {
  const text = (key, label, options) => <TextField key={key} label={label} value={style[key]} onChange={(value) => setStyle({ ...style, [key]: value })} {...options} />;
  const select = (key, label, items) => <FieldSelect key={key} label={label} value={style[key]} items={items} placeholder=""
    onChange={(value) => setStyle({ ...style, [key]: value })} />;
  return <>
    <Section title="Titles and appearance" open>
      {text("title", "Chart title", { maxLength: 140 })}{text("subtitle", "Subtitle", { maxLength: 200 })}
      {select("palette", "Palette", Object.keys(palettes))}
      {text("background", "Background hex (optional)", { placeholder: "#202235", maxLength: 9 })}
      {select("font", "Typography", ["Inter Variable", "Arial", "Georgia", "monospace"])}
      {text("fontSize", "Font size", { type: "number", min: 9, max: 24 })}
      {text("width", "Maximum width (px)", { type: "number", min: 280, max: 1600 })}
      {text("height", "Chart height (px)", { type: "number", min: 280, max: 900 })}
    </Section>
    <Section title="Axes, labels, and guides" open>
      {text("xTitle", "X axis title")}{text("yTitle", "Y axis title")}{text("secondaryTitle", "Secondary Y title")}
      {select("xScale", "X scale", ["linear", "log", "date", "category"])}
      {select("yScale", "Y scale", ["linear", "log", "date", "category"])}
      {select("number", "Number format", [["", "Automatic"], [",.0f", "Whole numbers"], [",.2f", "Two decimals"], ["$,.2f", "US dollars"], [".1%", "Percentage (fraction)"]])}
      {orientation != null && <FieldSelect label="Bar orientation" value={orientation} placeholder=""
        items={[["auto", "Chart default"], ["vertical", "Vertical"], ["horizontal", "Horizontal"]]} onChange={setOrientation} />}
      {select("legendPosition", "Legend position", ["top", "bottom", "right"])}
      {text("reference", "Horizontal reference", { type: "number", step: "any" })}
      {[["legend", "Show legend"], ["labels", "Data labels"], ["grid", "Gridlines"], ["trend", "Trendline for plotted numeric points"], ["animation", "Animate chart changes"]].map(([key, label]) =>
        <label className="studio-check" key={key}><input type="checkbox" checked={style[key]} onChange={(event) => setStyle({ ...style, [key]: event.target.checked })} />{label}</label>)}
    </Section>
  </>;
}

export function ResizeGrip({ label, orientation, value, update, min, max, opposite = false }) {
  const horizontal = orientation === "horizontal";
  const set = (next) => update(Math.max(min, Math.min(max, next)));
  return <div className={"studio-resize " + (horizontal ? "horizontal" : "")} role="separator" aria-orientation={orientation}
    aria-label={label} aria-valuenow={value} aria-valuemin={min} aria-valuemax={max} tabIndex={0}
    onPointerDown={(event) => {
      event.preventDefault();
      const grip = event.currentTarget, start = horizontal ? event.clientY : event.clientX;
      grip.setPointerCapture(event.pointerId);
      const move = (next) => set(value + ((horizontal ? next.clientY : next.clientX) - start) * (opposite ? -1 : 1));
      grip.addEventListener("pointermove", move);
      grip.addEventListener("lostpointercapture", () => grip.removeEventListener("pointermove", move), { once: true });
    }}
    onKeyDown={(event) => {
      if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
      event.preventDefault();
      set(value + (["ArrowRight", "ArrowDown"].includes(event.key) ? 16 : -16) * (opposite ? -1 : 1));
    }} />;
}
