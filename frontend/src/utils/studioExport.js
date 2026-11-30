import { downloadFile } from "./export.js";
import { exportStudioData } from "../api/client.js";

function trigger(url, filename) {
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
}

export async function studioExport(format, query, style, figure, plot) {
  if (format === "json") {
    downloadFile("visual-studio.json", JSON.stringify({ query, style }, null, 2), "application/json");
    return;
  }
  if (format === "csv" || format === "xlsx") {
    const blob = await exportStudioData(format, query);
    const url = URL.createObjectURL(blob);
    trigger(url, "visual-studio." + format);
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    return;
  }
  if (format === "html") {
    const { default: library } = await import("plotly.js-dist-min/plotly.min.js?url");
    const response = await fetch(library);
    if (!response.ok) throw Error("The interactive chart library could not be downloaded.");
    const source = (await response.text()).replace(/<\/script/gi, "<\\/script");
    const background = figure.layout.paper_bgcolor === "transparent"
      ? (figure.layout.font.color === "#514d65" ? "#f7f6fb" : "#141520") : figure.layout.paper_bgcolor;
    const encoded = JSON.stringify({ ...figure, layout: { ...figure.layout, paper_bgcolor: background } }).replaceAll("<", "\\u003c");
    const html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Visual Studio chart</title><style>body{margin:0;background:' + background + '}</style></head><body>'
      + '<div id="chart"></div><script type="application/json" id="figure">' + encoded
      + '</script><script>' + source + '</script><script>'
      + 'const f=JSON.parse(document.getElementById("figure").textContent);'
      + 'Plotly.newPlot("chart",f.data,f.layout,{responsive:true,displaylogo:false}).then(()=>{if(f.frames?.length)Plotly.addFrames("chart",f.frames)});'
      + '</script></body></html>';
    downloadFile("visual-studio.html", html, "text/html");
    return;
  }
  if (!plot?.element || !plot.Plotly) throw Error("Wait for the chart to finish rendering.");
  const width = Math.max(420, Math.round(plot.element.clientWidth));
  const height = Math.max(280, figure.layout.height || 420);
  const url = await plot.Plotly.toImage(plot.element, { format: format === "pdf" ? "png" : format, width, height });
  if (format === "pdf") {
    const { jsPDF } = await import("jspdf");
    const pdf = new jsPDF({ orientation: width > height ? "landscape" : "portrait", unit: "px", format: [width, height] });
    pdf.addImage(url, "PNG", 0, 0, width, height);
    pdf.save("visual-studio.pdf");
  } else trigger(url, "visual-studio." + format);
}
