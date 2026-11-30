import { useEffect, useRef, useState } from "react";

const loadEngine = (engine) => engine === "full" ? import("plotly.js-dist-min") : import("plotly.js-cartesian-dist-min");

export default function PlotlyView({ data, layout, config, style, useResizeHandler, engine, frames, onPlotReady, onPlotClick }) {
  const graph = useRef(null);
  const container = useRef(null);
  const instance = useRef(null);
  const boundFrames = useRef(0);
  const callback = useRef({ onPlotReady, onPlotClick });
  callback.current = { onPlotReady, onPlotClick };
  const sequence = useRef(Promise.resolve());
  const [error, setError] = useState("");

  useEffect(() => {
    const element = graph.current;
    return () => {
      sequence.current = sequence.current.finally(() => {
        instance.current?.purge(element);
        boundFrames.current = 0;
      }).catch(() => {});
    };
  }, []);

  useEffect(() => {
    let live = true;
    const element = graph.current;
    const click = (event) => callback.current.onPlotClick?.(event);
    sequence.current = sequence.current.then(async () => {
      if (!live) return;
      const { default: Plotly } = await loadEngine(engine);
      if (!live) return;
      if (instance.current && instance.current !== Plotly) {
        instance.current.purge(element);
        boundFrames.current = 0;
      }
      instance.current = Plotly;
      if (boundFrames.current) await Plotly.deleteFrames(element, Array.from({ length: boundFrames.current }, (_, index) => index));
      await Plotly.react(element, structuredClone(data), structuredClone(layout), config);
      boundFrames.current = frames?.length || 0;
      if (boundFrames.current) await Plotly.addFrames(element, structuredClone(frames));
      if (live) {
        element.on?.("plotly_click", click);
        callback.current.onPlotReady?.({ Plotly, element, data, layout });
        setError("");
      }
    }).catch((reason) => {
      if (import.meta.env.DEV) console.error("Chart rendering:", reason);
      if (live) setError("The chart could not be displayed.");
    });
    return () => { live = false; element.removeListener?.("plotly_click", click); };
  }, [data, layout, config, engine, frames]);

  useEffect(() => {
    if (!useResizeHandler) return;
    let frame;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const element = graph.current;
        if (element?.data && container.current?.clientWidth) instance.current?.Plots.resize(element).catch(() => {});
      });
    });
    observer.observe(container.current);
    return () => { observer.disconnect(); cancelAnimationFrame(frame); };
  }, [useResizeHandler]);

  return <div ref={container} style={style}>
    {error && <p className="error-banner" role="alert">{error}</p>}
    <div ref={graph} style={{ minHeight: layout.height }} aria-label="Interactive dataset chart" />
  </div>;
}
