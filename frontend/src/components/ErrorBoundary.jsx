import { Component } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";

export class ErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() { return { failed: true }; }

  componentDidCatch(error) {
    if (import.meta.env.DEV) console.error("Workspace panel:", error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return <div className="page-shell"><div className="panel p-5" role="alert">
      <div className="flex items-center gap-2 mb-2"><AlertCircle size={17} className="text-amber-400" /><h2 className="font-semibold">This view could not load</h2></div>
      <p className="text-xs text-ink-300 mb-4">Reload the workspace and try again.</p>
      <button type="button" className="button secondary" onClick={() => window.location.reload()}><RefreshCw size={14} /> Reload workspace</button>
    </div></div>;
  }
}
