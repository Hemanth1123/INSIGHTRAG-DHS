import { useEffect, useRef, useState } from "react";
import { Download, Maximize2, X } from "lucide-react";
import InteractivePlot from "./InteractivePlot.jsx";
import { useWorkspace } from "../context/WorkspaceContext.jsx";
import { downloadCsv } from "../utils/export.js";

function Visual({ chart, title, height, theme }) {
  if (chart.type === "image") {
    return <img src={chart.src} alt={title || "Dataset visualization"} loading="lazy" decoding="async"
      className="chart-image" style={{ maxHeight: height }} />;
  }
  const light = theme === "light";
  const text = light ? "#504f69" : "#b8b7cf";
  const grid = light ? "#e1e0ee" : "#292b3c";
  const layout = {
    ...chart.layout, title: undefined,
    paper_bgcolor: "transparent", plot_bgcolor: "transparent",
    font: { color: text, family: "Inter Variable, system-ui, sans-serif", size: 11 },
    colorway: light ? ["#6d57d7", "#168799", "#b44f9c", "#3a64c1", "#a96225"] : ["#9f8aff", "#72cce0", "#ef9aca", "#7da5fd", "#eeb075"],
    margin: { t: 15, r: 18, b: 58, l: 55 },
    xaxis: { ...chart.layout?.xaxis, gridcolor: grid, automargin: true },
    yaxis: { ...chart.layout?.yaxis, gridcolor: grid, automargin: true },
    autosize: true, height,
  };
  return <InteractivePlot data={chart.data} layout={layout} config={{ displaylogo: false, responsive: true,
    modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"] }} style={{ width: "100%" }} useResizeHandler />;
}

export default function ChartCard({ title, subtitle, chart, aiInsight, height = 320 }) {
  const { theme } = useWorkspace();
  const [expanded, setExpanded] = useState(false);
  const dialog = useRef(null);
  useEffect(() => {
    if (expanded) dialog.current?.showModal();
  }, [expanded]);
  if (!chart) return null;

  function exportData() {
    const trace = chart.data?.[0];
    const x = trace?.labels || trace?.x;
    const y = trace?.values || trace?.y;
    if (!Array.isArray(x) || !Array.isArray(y)) return;
    downloadCsv("visualization.csv", ["Category", "Value"], x.map((value, index) => ({ Category: value, Value: y[index] })));
  }
  const canExport = Array.isArray(chart.data?.[0]?.x || chart.data?.[0]?.labels)
    && Array.isArray(chart.data?.[0]?.y || chart.data?.[0]?.values)
    && chart.data?.[0]?.type !== "heatmap";

  return <div className="panel chart-card">
    <div><div className="chart-titlebar"><div className="min-w-0">
      <h3 className="text-xs font-semibold break-words">{title || "Visualization"}</h3>
      {subtitle && <p className="text-[11px] text-ink-500 leading-relaxed mt-1">{subtitle}</p>}</div>
      <div className="chart-tools">
        {chart.type === "image" ? <a href={chart.src} download="visualization.png" className="icon-button small" title="Download chart image" aria-label="Download chart image"><Download size={14} /></a>
          : canExport && <button className="icon-button small" type="button" title="Export plotted values" aria-label="Export plotted values" onClick={exportData}><Download size={14} /></button>}
        <button className="icon-button small" type="button" title="Expand chart" aria-label="Expand chart" onClick={() => setExpanded(true)}><Maximize2 size={14} /></button>
      </div>
    </div>
      <Visual chart={chart} title={title} height={height} theme={theme} />
    </div>
    {aiInsight && <div className="mt-3 pt-3 border-t border-line"><strong className="text-[10px] text-amber-400">AI insight</strong><p className="text-xs text-ink-300 mt-1 leading-relaxed">{aiInsight}</p></div>}
    {expanded && <dialog ref={dialog} className="workspace-dialog chart-dialog" aria-label={title || "Expanded chart"} onCancel={(event) => { event.preventDefault(); setExpanded(false); }}
      onClick={(event) => { if (event.target === dialog.current) setExpanded(false); }}>
      <div className="dialog-content"><div className="dialog-title"><h2>{title || "Visualization"}</h2>
        <button className="icon-button" aria-label="Close expanded chart" onClick={() => setExpanded(false)}><X size={17} /></button></div>
        <Visual chart={chart} title={title} height={Math.min(630, Math.round(window.innerHeight * 0.68))} theme={theme} /></div>
    </dialog>}
  </div>;
}
