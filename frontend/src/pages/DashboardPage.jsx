import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowDownToLine, LineChart, Loader2, RefreshCcw, Sparkles } from "lucide-react";
import { useDataset } from "../context/DatasetContext.jsx";
import { getEDA, getExecutiveSummary } from "../api/client.js";
import LazyChartCard from "../components/LazyChartCard.jsx";
import ChartExplorer from "../components/ChartExplorer.jsx";
import { downloadFile } from "../utils/export.js";
import StatTile from "../components/StatTile.jsx";
import { ErrorBoundary } from "../components/ErrorBoundary.jsx";

function QuickDistributions({ charts }) {
  return (
    <section>
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide">Quick distributions</h2>
      <div className="grid gap-3 lg:grid-cols-3">
        {charts.map(({ title, bars }) => {
          const maxCount = Math.max(...bars.map((bar) => bar.count), 1);
          return (
            <div key={title} className="rounded-lg border border-line bg-panel p-4">
              <h3 className="mb-3 break-words text-sm font-medium">{title}</h3>
              <ul className="space-y-1.5">
                {bars.map(({ label, count }, index) => (
                  <li key={index} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-2 text-xs text-ink-300">
                    <span className="truncate" title={label}>{label}</span>
                    <div aria-hidden="true" className="h-1.5 rounded-full bg-panel2">
                      <div className="h-full rounded-full bg-amber-400/80" style={{ width: count / maxCount * 100 + "%" }} />
                    </div>
                    <span>{count.toLocaleString()}</span>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function DetailedCharts({ results }) {
  const custom = results.custom_analyses ?? [];
  const bivariate = custom.filter((analysis) => analysis.type === "bivariate");
  const multivariate = custom.filter((analysis) => analysis.type === "multivariate");
  const other = custom.filter((analysis) => analysis.type !== "bivariate" && analysis.type !== "multivariate");
  return (
    <>
      {results.correlation && (
        <section>
          <h2 className="text-sm font-semibold text-ink-100 mb-3 uppercase tracking-wide">
            Correlation
          </h2>
          <LazyChartCard
            chart={results.correlation}
            aiInsight={results.correlation_insight}
            height={420}
          />
        </section>
      )}

      {(results.numerical_columns?.length ?? 0) > 0 && (
        <section>
          <h2 className="text-sm font-semibold text-ink-100 mb-3 uppercase tracking-wide">
            Numerical Columns
          </h2>
          <div className="grid md:grid-cols-2 gap-4">
            {results.numerical_columns.map((col, index) => (
              <LazyChartCard
                key={index}
                title={col.chart?.layout?.title?.text || col.name}
                chart={col.chart}
                aiInsight={col.ai_insight}
              />
            ))}
          </div>
        </section>
      )}

      {(results.categorical_columns?.length ?? 0) > 0 && (
        <section>
          <h2 className="text-sm font-semibold text-ink-100 mb-3 uppercase tracking-wide">
            Categorical Columns
          </h2>
          <div className="grid md:grid-cols-2 gap-4">
            {results.categorical_columns.map((col, index) => (
              <LazyChartCard
                key={index}
                title={col.chart?.layout?.title?.text || col.name}
                chart={col.chart}
                aiInsight={col.ai_insight}
              />
            ))}
          </div>
        </section>
      )}

      {bivariate.length > 0 && (
        <section>
          <h2 className="text-sm font-semibold text-ink-100 mb-3 uppercase tracking-wide">
            Bivariate Analysis
          </h2>
          <div className="grid md:grid-cols-2 gap-4">
            {bivariate.map((a, i) => (
              <LazyChartCard
                key={i}
                title={a.title}
                subtitle={a.reasoning}
                chart={a.chart}
                aiInsight={a.ai_insight}
              />
            ))}
          </div>
        </section>
      )}

      {multivariate.length > 0 && (
        <section>
          <h2 className="text-sm font-semibold text-ink-100 mb-3 uppercase tracking-wide">
            Multivariate Analysis
          </h2>
          <div className="grid md:grid-cols-2 gap-4">
            {multivariate.map((a, i) => (
              <LazyChartCard
                key={i}
                title={a.title}
                subtitle={a.reasoning}
                chart={a.chart}
                aiInsight={a.ai_insight}
              />
            ))}
          </div>
        </section>
      )}

      {other.length > 0 && (
        <section>
          <h2 className="text-sm font-semibold text-ink-100 mb-3 uppercase tracking-wide">
            Additional Analysis
          </h2>
          <div className="grid md:grid-cols-2 gap-4">
            {other.map((a, i) => (
              <LazyChartCard
                key={i}
                title={a.title}
                subtitle={a.reasoning}
                chart={a.chart}
                aiInsight={a.ai_insight}
              />
            ))}
          </div>
        </section>
      )}
    </>
  );
}

function Dashboard({ dataset }) {
  const { eda, setEda, summary, setSummary } = useDataset();
  const [tab, setTab] = useState("Overview");
  const [overview, setOverview] = useState(null);
  const [distributions, setDistributions] = useState([]);
  const [partial, setPartial] = useState(null);
  const [progress, setProgress] = useState(eda ? "" : "Computing dataset totalsâ€¦");
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const completed = useRef(Boolean(eda));
  const datasetId = dataset.dataset_id;
  const results = eda ?? partial;
  const totals = results?.summary ?? overview;
  const quickCharts = results?.quick_distributions ?? distributions;
  const chartCount = [results?.numerical_columns, results?.categorical_columns, results?.custom_analyses]
    .reduce((total, section) => total + (section?.filter((item) => item.chart).length ?? 0), Number(Boolean(results?.correlation)));

  useEffect(() => {
    if (completed.current) return;
    const controller = new AbortController();
    const { signal } = controller;

    getEDA(datasetId, {
      signal,
      onEvent: (event) => {
        if (signal.aborted) return;
        if (event.type === "overview") setOverview(event.data);
        if (event.type === "distributions") setDistributions(event.data);
        if (event.type === "results") setPartial(event.data);
        if (event.type === "progress") setProgress(event.message);
      },
    }).then((data) => {
      if (signal.aborted) return;
      completed.current = true;
      setEda(data);
      setPartial(null);
      setProgress("");
    }).catch((err) => {
      if (signal.aborted) return;
      setError(err.message || "Failed to run analysis.");
      setProgress("");
    });

    return () => controller.abort();
  }, [datasetId, revision, setEda]);

  const hasResults = Boolean(results);
  useEffect(() => {
    if (!hasResults || summary) return;
    const controller = new AbortController();
    getExecutiveSummary(datasetId, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setSummary(data.executive_summary);
      })
      .catch((err) => {
        if (!controller.signal.aborted) console.error("Executive summary:", err);
      });
    return () => controller.abort();
  }, [datasetId, hasResults, summary, setSummary]);

  function rerun() {
    completed.current = false;
    setEda(null);
    setPartial(null);
    setSummary(null);
    setError("");
    setProgress("Computing dataset totalsâ€¦");
    setRevision((current) => current + 1);
  }

  return (
    <div className="page-shell">
      <div className="page-heading">
        <div><h1>Dashboard</h1><p>{dataset.filename}</p></div>
        <div className="flex flex-wrap gap-2">
          <Link className="button secondary" to="/datasets?view=compare">Compare datasets</Link>
          <Link className="button primary" to="/studio">Visual Studio</Link>
          <button type="button" className="button secondary" disabled={!totals}
            onClick={() => downloadFile("dataset-summary.json", JSON.stringify({ dataset: dataset.filename, summary: totals, executive_summary: summary }, null, 2), "application/json")}>
            <ArrowDownToLine size={14} /> Export summary
          </button>
          {!progress && <button type="button" onClick={rerun} className="button secondary"><RefreshCcw size={13} /> Refresh</button>}
        </div>
      </div>
      <div role="tablist" aria-label="Dashboard views" className="inspector-tabs mb-4 px-0">
        {["Overview", "Interactive charts"].map((item) => <button key={item} role="tab" aria-selected={tab === item} onClick={() => setTab(item)}>{item}</button>)}
      </div>
      {tab === "Interactive charts" ? <ChartExplorer dataset={dataset} /> : <div className="space-y-5">
      <div className="grid grid-cols-2 gap-2 xl:grid-cols-5">
        <StatTile label="Rows" value={(totals?.rows ?? dataset.rows).toLocaleString()} />
        <StatTile label="Columns" value={totals?.columns ?? dataset.columns} />
        <StatTile label="Memory" value={totals ? totals.memory_mb + " MB" : "â€”"} />
        <StatTile label="Missing values" value={totals?.missing_values_total?.toLocaleString() ?? "â€”"}
          accent={totals?.missing_values_total > 0} />
        <StatTile label="Duplicate rows" value={totals?.duplicate_rows?.toLocaleString() ?? "â€”"}
          accent={totals?.duplicate_rows > 0} />
      </div>

      {progress && (
        <p role="status" className="flex items-center gap-2 text-sm text-ink-300">
          <Loader2 size={16} className="shrink-0 animate-spin text-amber-400" />
          {progress}
        </p>
      )}
      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-md border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-400">
          <AlertCircle size={15} className="mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {quickCharts.length > 0 && <QuickDistributions charts={quickCharts} />}
      {results && <><p className="text-xs text-ink-300">{chartCount.toLocaleString()} generated charts</p><DetailedCharts results={results} /></>}
      {summary && (
        <div className="rounded-lg border border-amber-400/30 bg-panel p-5">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-medium">
            <Sparkles size={16} className="text-amber-400" />
            Executive Summary
          </h2>
          <p className="text-sm leading-relaxed text-ink-300">{summary}</p>
        </div>
      )}
      </div>}
    </div>
  );
}

export default function DashboardPage() {
  const { dataset } = useDataset();
  if (!dataset) return <div className="page-shell"><div className="page-heading"><div><h1>Dashboard</h1><p>Explore statistics and charts from your active dataset.</p></div></div>
    <div className="context-empty"><span className="context-empty-icon"><LineChart size={22} /></span><strong>No dataset selected</strong>
      <p>Import a file or choose a dataset from your library.</p>
      <div className="flex flex-wrap justify-center gap-2 mt-3"><Link to="/" className="button primary">Import dataset</Link><Link to="/datasets" className="button secondary">Browse datasets</Link></div>
    </div></div>;
  return (
    <ErrorBoundary key={dataset.dataset_id}>
      <Dashboard dataset={dataset} />
    </ErrorBoundary>
  );
}
