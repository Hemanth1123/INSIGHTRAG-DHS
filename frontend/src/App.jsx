import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Route, Routes, NavLink, Link, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, domAnimation, LazyMotion, MotionConfig, m } from "motion/react";
import {
  ArrowRight, BarChart3, Bookmark, LineChart, Check, ChevronRight,
  Database, Layers3, Menu, MessageSquare, Moon, PanelLeftClose, PanelLeftOpen,
  PanelRightClose, PanelRightOpen, Plus, Search, Settings2, Sun, X,
} from "lucide-react";
import UploadPage from "./pages/UploadPage.jsx";
import { useDataset } from "./context/DatasetContext.jsx";
import { useStored, useWorkspace, WorkspaceProvider } from "./context/WorkspaceContext.jsx";
import Inspector from "./components/Inspector.jsx";
import { ErrorBoundary } from "./components/ErrorBoundary.jsx";

const VisualStudio = lazy(() => import("./pages/VisualStudio.jsx"));
const DashboardPage = lazy(() => import("./pages/DashboardPage.jsx"));
const ModelPage = lazy(() => import("./pages/ModelPage.jsx"));
const ChatPage = lazy(() => import("./pages/ChatPage.jsx"));
const DatasetsPage = lazy(() => import("./pages/DatasetsPage.jsx"));

const nav = [
  { path: "/", label: "New analysis", icon: Plus },
  { path: "/datasets", label: "Datasets", icon: Database },
  { path: "/dashboard", label: "Dashboard", icon: LineChart },
  { path: "/studio", label: "Visual Studio", icon: BarChart3 },
  { path: "/chat", label: "AI analyst", icon: MessageSquare },
  { path: "/model", label: "Data modeling", icon: Layers3 },
];

function WorkspaceDialog({ title, children, onClose }) {
  const ref = useRef(null);
  useEffect(() => { ref.current.showModal(); ref.current.querySelector("input")?.focus(); }, []);
  return (
    <dialog ref={ref} className="workspace-dialog" aria-label={title} onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => { if (event.target === ref.current) onClose(); }}>
      <m.div className="dialog-content" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
        <div className="dialog-title"><h2>{title}</h2><button className="icon-button" aria-label="Close dialog" onClick={onClose}><X size={16} /></button></div>
        {children}
      </m.div>
    </dialog>
  );
}

function Shell() {
  const { dataset, datasets, setDataset } = useDataset();
  const { theme, setTheme, threads, session, setSession, saved, notice } = useWorkspace();
  const [collapsed, setCollapsed] = useStored("insight-sidebar", false);
  const [rightVisible, setRightVisible] = useStored("insight-inspector", true);
  const [rightWidth, setRightWidth] = useStored("insight-inspector-width", 296);
  const [drawer, setDrawer] = useState("");
  const [dialog, setDialog] = useState("");
  const [search, setSearch] = useState("");
  const [savedId, setSavedId] = useState("");
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const studio = pathname === "/studio";
  const active = nav.find((item) => item.path === pathname) || nav[0];
  const savedItem = saved.find((item) => item.id === savedId);
  const nearbyThreads = threads.filter((item) => item.datasetId === dataset?.dataset_id).slice(0, 5);
  const nextTheme = theme === "dark" ? "light" : "dark";
  const width = Math.max(256, Math.min(420, rightWidth));

  useEffect(() => {
    function keyboard(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearch("");
        setDialog((current) => current === "commands" ? "" : "commands");
      } else if (event.key === "Escape") setDrawer("");
    }
    window.addEventListener("keydown", keyboard);
    return () => window.removeEventListener("keydown", keyboard);
  }, []);

  function visit(path) {
    setDialog("");
    setDrawer("");
    navigate(path);
  }

  function openThread(id) {
    setSession(id);
    visit("/chat");
  }

  const commands = [
    ...nav.map(({ label, path, icon }) => ({ label, icon, action: () => visit(path) })),
    { label: "Start a conversation", icon: MessageSquare, action: () => openThread(crypto.randomUUID()) },
    { label: "Switch appearance", icon: theme === "dark" ? Sun : Moon, action: () => { setTheme(nextTheme); setDialog(""); } },
    ...datasets.map((item) => ({ label: item.filename, icon: Database, action: () => { setDataset(item); setSession("default"); visit("/datasets"); } })),
  ].filter(({ label }) => label.toLowerCase().includes(search.toLowerCase()));

  function resize(event) {
    event.preventDefault();
    const origin = event.clientX;
    const size = width;
    const grip = event.currentTarget;
    const shell = grip.closest(".workspace-shell");
    let next = size;
    shell.dataset.resizing = "true";
    grip.setPointerCapture(event.pointerId);
    function move(event) {
      next = Math.max(256, Math.min(420, size + origin - event.clientX));
      shell.style.setProperty("--inspector-width", next + "px");
    }
    function stop() {
      grip.removeEventListener("pointermove", move);
      delete shell.dataset.resizing;
      setRightWidth(next);
    }
    grip.addEventListener("pointermove", move);
    grip.addEventListener("lostpointercapture", stop, { once: true });
  }

  return (
    <div className="workspace-shell" data-left={collapsed ? "collapsed" : "open"}
      data-right={!studio && rightVisible ? "open" : "closed"} data-studio={studio || undefined} data-drawer={drawer}
      style={{ "--inspector-width": width + "px" }}>
      {drawer && <button className="drawer-scrim" onClick={() => setDrawer("")} aria-label="Close panel" />}
      <aside className="rail" aria-label="Workspace navigation">
        <div className="rail-top">
          <Link to="/" className="brand" aria-label="insight home" onClick={() => setDrawer("")}>
            <span className="brand-mark"><LineChart size={19} strokeWidth={1.8} /></span>
            <span className="rail-copy brand-name">insight<span>.</span><small>Analytics workspace</small></span>
          </Link>
          <button className="icon-button rail-toggle" title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} onClick={() => setCollapsed(!collapsed)}>
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
        </div>
        <div className="rail-body">
          <NavLink to="/" end className="new-analysis" title="New analysis" onClick={() => setDrawer("")}>
            <Plus size={17} /><span className="rail-copy">New analysis</span>
          </NavLink>
          <div className="rail-group">
            <p className="rail-caption rail-copy">Workspace</p>
            {nav.slice(1).map(({ path, label, icon: Icon }) => (
              <NavLink key={path} to={path} title={label} onClick={() => setDrawer("")}
                className={({ isActive }) => "rail-link" + (isActive ? " active" : "")}>
                <Icon size={17} strokeWidth={1.65} /><span className="rail-copy">{label}</span>
              </NavLink>
            ))}
          </div>
          <div className="rail-group rail-copy">
            <div className="rail-section-heading"><p className="rail-caption">Conversations</p>
              <button className="icon-button small" aria-label="New conversation" disabled={!dataset} onClick={() => openThread(crypto.randomUUID())}><Plus size={15} /></button></div>
            {nearbyThreads.length ? nearbyThreads.map((item) => (
              <button key={item.id} className={"rail-link thread-link" + (pathname === "/chat" && item.id === session ? " active" : "")}
                title={item.title} onClick={() => openThread(item.id)}><MessageSquare size={14} /><span>{item.title}</span></button>
            )) : <p className="rail-empty">No conversations yet</p>}
          </div>
          <div className="rail-group rail-copy">
            <p className="rail-caption">Saved analyses</p>
            {saved.filter((item) => item.datasetId === dataset?.dataset_id).slice(0, 5).map((item) => (
              <button key={item.id} className="rail-link thread-link" title={item.title} onClick={() => { setSavedId(item.id); setDialog("saved"); }}>
                <Bookmark size={14} /><span>{item.title}</span>
              </button>
            ))}
            {!saved.some((item) => item.datasetId === dataset?.dataset_id) && <p className="rail-empty">No saved analyses yet</p>}
          </div>
        </div>
        <button className="profile-button" title="Workspace settings" onClick={() => { setDialog("settings"); setDrawer(""); }}>
          <span className="avatar">W</span><span className="rail-copy profile-copy">My workspace<small>Personal workspace</small></span>
          <Settings2 size={16} className="rail-copy" />
        </button>
      </aside>

      <header className="workspace-header">
        <button className="icon-button mobile-toggle" aria-label="Open navigation" onClick={() => setDrawer("left")}><Menu size={19} /></button>
        <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={13} /><strong>{active.label}</strong></div>
        <div className="header-actions">
          <button className="command-trigger" onClick={() => { setSearch(""); setDialog("commands"); }} aria-keyshortcuts="Control+K Meta+K">
            <Search size={15} /><span>Search commands</span><kbd>Ctrl K</kbd>
          </button>
          <button className="icon-button theme-toggle" aria-label={nextTheme === "light" ? "Use light theme" : "Use dark theme"}
            title={nextTheme === "light" ? "Use light theme" : "Use dark theme"} onClick={() => setTheme(nextTheme)}>
            {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          {!studio && <><span className="header-divider" />
          <button className="icon-button desktop-inspector" aria-label={rightVisible ? "Hide context panel" : "Show context panel"}
            title={rightVisible ? "Hide context panel" : "Show context panel"} onClick={() => setRightVisible(!rightVisible)}>
            {rightVisible ? <PanelRightClose size={18} /> : <PanelRightOpen size={18} />}
          </button>
          <button className="icon-button mobile-inspector" aria-label="Open context panel" onClick={() => setDrawer("right")}><PanelRightOpen size={18} /></button></>}
        </div>
      </header>

      <main className={"workspace-main" + (pathname === "/chat" ? " chat-main" : "")} id="workspace-content">
        <ErrorBoundary key={pathname + (dataset?.dataset_id ?? "")}>
        <Suspense fallback={<div className="page-loading" role="status" aria-label="Loading workspace"><span /><span /><span /></div>}>
          <m.div key={pathname} className="route-surface" initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.16 }}>
            <Routes>
              <Route path="/" element={<UploadPage />} />
              <Route path="/datasets" element={<DatasetsPage />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/chat" element={<ChatPage />} />
              <Route path="/studio" element={<VisualStudio />} />
              <Route path="/model" element={<ModelPage key={dataset?.dataset_id} />} />
              <Route path="*" element={<UploadPage />} />
            </Routes>
          </m.div>
        </Suspense>
        </ErrorBoundary>
      </main>

      {!studio && <aside className="inspector" aria-label="Dataset context">
        <div className="resize-grip" role="separator" aria-label="Resize context panel" aria-orientation="vertical"
          aria-valuemin={256} aria-valuemax={420} aria-valuenow={width} tabIndex={0} onPointerDown={resize}
          onKeyDown={(event) => {
            if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
            event.preventDefault();
            setRightWidth(Math.max(256, Math.min(420, width + (event.key === "ArrowLeft" ? 16 : -16))));
          }} />
        <Inspector onClose={() => { drawer ? setDrawer("") : setRightVisible(false); }} />
      </aside>}

      {dialog === "commands" && (
        <WorkspaceDialog title="Command palette" onClose={() => setDialog("")}>
          <div className="palette-input"><Search size={17} /><input autoFocus value={search} placeholder="Find a page, dataset, or action…"
            aria-label="Search commands" onChange={(event) => setSearch(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") commands[0]?.action();
              if (event.key === "ArrowDown") {
                event.preventDefault();
                event.currentTarget.closest("dialog").querySelector(".palette-row")?.focus();
              }
            }} /><kbd>Esc</kbd></div>
          <div className="palette-results">{commands.length ? commands.map(({ label, icon: Icon, action }, index) =>
            <button key={label + index} className="palette-row" onClick={action} onKeyDown={(event) => {
              if (!["ArrowUp", "ArrowDown"].includes(event.key)) return;
              event.preventDefault();
              const row = event.currentTarget;
              (event.key === "ArrowDown" ? row.nextElementSibling : row.previousElementSibling || row.closest("dialog").querySelector("input"))?.focus();
            }}><Icon size={17} />{label}<ArrowRight size={14} /></button>)
            : <p className="rail-empty">No matching commands</p>}</div>
        </WorkspaceDialog>
      )}
      {dialog === "settings" && (
        <WorkspaceDialog title="Workspace settings" onClose={() => setDialog("")}>
          <div className="settings-row"><div><strong>Appearance</strong><p>Choose a theme for this browser.</p></div>
            <select value={theme} aria-label="Appearance" onChange={(event) => setTheme(event.target.value)}><option value="dark">Dark</option><option value="light">Light</option></select></div>
          <div className="settings-row"><div><strong>Context panel</strong><p>Show your dataset and calculation evidence.</p></div>
            <input type="checkbox" checked={rightVisible} onChange={(event) => setRightVisible(event.target.checked)} aria-label="Show context panel" /></div>
        </WorkspaceDialog>
      )}
      {dialog === "saved" && savedItem && (
        <WorkspaceDialog title="Saved analysis" onClose={() => setDialog("")}>
          <pre className="saved-content">{savedItem.content}</pre>
          <button className="button secondary" onClick={() => openThread(savedItem.sessionId)}><MessageSquare size={15} /> Open conversation</button>
        </WorkspaceDialog>
      )}
      <AnimatePresence>
        {notice && <m.div className="toast" role="status" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
          <Check size={16} />{notice}
        </m.div>}
      </AnimatePresence>
    </div>
  );
}

export default function App() {
  return <MotionConfig reducedMotion="user"><LazyMotion features={domAnimation}><WorkspaceProvider><Shell /></WorkspaceProvider></LazyMotion></MotionConfig>;
}
