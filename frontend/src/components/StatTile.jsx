import { Activity, Database, Layers3, ScanLine, Table2 } from "lucide-react";
import { m } from "motion/react";

const icons = { Rows: Table2, Columns: Layers3, Memory: Database, "Missing values": ScanLine, "Duplicate rows": Activity };

export default function StatTile({ label, value, accent = false }) {
  const Icon = icons[label] || Table2;
  return <m.div className="panel kpi" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.18 }}>
    <div className="kpi-label"><Icon size={14} />{label}</div>
    <strong className={accent ? "text-amber-400" : undefined}>{value}</strong>
  </m.div>;
}
