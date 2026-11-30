import { memo, useMemo } from "react";
import InteractivePlot from "./InteractivePlot.jsx";
import { initialStyle, palettes } from "./StudioControls.jsx";

const clamp = (value, min, max, fallback) => Number(value) ? Math.max(min, Math.min(max, Number(value))) : fallback;

export function plotFigure(chart, format, theme) {
  const style = { ...initialStyle, ...format };
  const light = theme === "light";
  const color = light ? "#514d65" : "#dad6ef";
  const grid = light ? "#dedceb" : "#303247";
  const background = /^#[0-9a-f]{3}([0-9a-f]{3})?$/i.test(style.background) ? style.background : "transparent";
  const data = chart.data.map((item) => {
    const trace = { ...item };
    if (style.labels && trace.type === "bar") {
      trace.text = trace.orientation === "h" ? trace.x : trace.y;
      trace.textposition = "auto";
    } else if (style.labels && trace.type === "pie") trace.textinfo = "label+value";
    return trace;
  });
  const title = (source, custom) => custom ? { text: custom } : typeof source === "string" ? { text: source } : source;
  const axis = (original, custom, scale) => ({
    ...original, title: title(original?.title, custom), showgrid: style.grid, gridcolor: grid, automargin: true,
    ...(scale !== "linear" ? { type: scale } : {}), ...(style.number ? { tickformat: style.number } : {}),
  });
  const layout = {
    ...chart.layout, paper_bgcolor: background, plot_bgcolor: background,
    font: { family: style.font, size: clamp(style.fontSize, 9, 24, 12), color },
    colorway: palettes[style.palette] ?? palettes.iris, showlegend: style.legend,
    legend: style.legendPosition === "right" ? { x: 1.01 } : { orientation: "h", y: style.legendPosition === "bottom" ? -.22 : 1.1 },
    height: clamp(style.height, 280, 900, 450), autosize: true, margin: { t: 48, r: 30, b: 66, l: 55 },
    transition: { duration: style.animation && !window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 160 : 0 },
    xaxis: axis(chart.layout.xaxis, style.xTitle, style.xScale),
    yaxis: axis(chart.layout.yaxis, style.yTitle, style.yScale),
  };
  if (chart.layout.xaxis2) layout.xaxis2 = axis(chart.layout.xaxis2, style.secondaryTitle, style.xScale);
  if (chart.layout.yaxis2) layout.yaxis2 = axis(chart.layout.yaxis2, style.secondaryTitle, style.yScale);
  if (style.title || style.subtitle) {
    layout.title = { text: [style.title, style.subtitle].filter(Boolean).join("<br>"), x: .02, y: .98 };
    layout.margin.t = style.subtitle ? 95 : 73;
  }
  if (style.reference !== "" && Number.isFinite(Number(style.reference)) && data.some((trace) => Array.isArray(trace.y) && !trace.orientation)) {
    layout.shapes = [...(layout.shapes || []), { type: "line", xref: "paper", x0: 0, x1: 1, y0: Number(style.reference),
      y1: Number(style.reference), line: { color, dash: "dash" } }];
  }
  const first = data[0];
  if (style.trend && first?.type === "scatter" && first.x?.length > 1 && first.x.every(Number.isFinite) && first.y.every(Number.isFinite)) {
    const n = first.x.length;
    const mx = first.x.reduce((a, b) => a + b, 0) / n, my = first.y.reduce((a, b) => a + b, 0) / n;
    const v = first.x.reduce((sum, x) => sum + (x - mx) ** 2, 0);
    if (v) {
      const b = first.x.reduce((sum, x, index) => sum + (x - mx) * (first.y[index] - my), 0) / v;
      const x = [Math.min(...first.x), Math.max(...first.x)];
      data.push({ type: "scatter", mode: "lines", x, y: x.map((value) => my + b * (value - mx)), name: "Fit to displayed points", line: { dash: "dash" } });
    }
  }
  return { data, layout, frames: chart.frames, engine: chart.engine };
}

const config = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["toImage", "lasso2d"] };

export default memo(function StudioFigure({ result, style, theme, onPlotReady, onCross, height }) {
  const figure = useMemo(() => result?.chart && plotFigure(result.chart, height ? { ...style, height } : style, theme), [result, style, theme, height]);
  if (!figure?.data?.length) return <div className="studio-chart-empty">No observations match this chart and selection.</div>;
  const plan = result.evidence.plan;
  const seriesKey = JSON.stringify([plan.chart, plan.orientation, plan.fields, style?.xScale, style?.yScale]);
  const onClick = (event) => {
    if (!onCross || !result.evidence.cross_field) return;
    const point = event.points?.[0];
    const value = point?.[result.evidence.cross_axis];
    if (value !== undefined && value !== null && !point?.data?.name?.includes("fit")) onCross(result.evidence.cross_field, String(value));
  };
  return <div className="studio-plot" style={{ maxWidth: style?.width ? clamp(style.width, 280, 1600, 800) : undefined }}>
    <InteractivePlot key={seriesKey} {...figure} config={config} style={{ width: "100%" }} useResizeHandler onPlotReady={(value) => {
      if (value.data === figure.data && value.layout === figure.layout) onPlotReady?.({ ...value, result, style, theme });
    }} onPlotClick={onClick} />
  </div>;
});
