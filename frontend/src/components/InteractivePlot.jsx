import { lazy, Suspense } from "react";

const Plot = lazy(() => import("./PlotlyView.jsx"));

export default function InteractivePlot(props) {
  return <Suspense fallback={<div className="page-loading" role="status" aria-label="Loading interactive chart"><span /><span /><span /></div>}>
    <Plot {...props} />
  </Suspense>;
}
