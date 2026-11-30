import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowUpRight, LineChart, Database, FileUp, Layers3, LoaderCircle, Plus, ShieldCheck } from "lucide-react";
import { uploadDataset } from "../api/client.js";
import { useDataset } from "../context/DatasetContext.jsx";
import { useWorkspace } from "../context/WorkspaceContext.jsx";

export default function UploadPage() {
  const [drag, setDrag] = useState(false);
  const [file, setFile] = useState("");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const active = useRef(false);
  const picker = useRef();
  const { setDataset } = useDataset();
  const { notify, setSession } = useWorkspace();
  const navigate = useNavigate();

  async function upload(selected) {
    if (!selected || active.current) return;
    active.current = true;
    setFile(selected.name);
    setProgress(0);
    setError("");
    try {
      const data = await uploadDataset(selected, false, (event) => {
        if (event.total) setProgress(Math.round(event.loaded / event.total * 100));
      });
      setDataset(data);
      setSession("default");
      notify("Dataset imported");
      navigate("/dashboard");
    } catch (err) {
      setError(typeof err.response?.data?.detail === "string" ? err.response.data.detail : "Upload failed. Check the file and try again.");
    } finally {
      active.current = false;
      setFile("");
    }
  }

  return <div className="intake">
    <div className="intake-hero">
      <div className="ambient" aria-hidden="true"><div className="ambient-grid" /><div className="ambient-orbit" />
        <div className="ambient-orbit second" /><div className="ambient-glyph"><Layers3 size={26} strokeWidth={1.5} /></div></div>
      <span className="intake-kicker"><Database size={11} /> Data workspace</span>
      <h1>Turn data into<br /><em>insight.</em></h1>
      <p>Bring your data into one workspace to explore patterns, connect tables, and ask better questions.</p>
    </div>
    <div className="dropzone" data-active={drag} onDragOver={(event) => { event.preventDefault(); setDrag(true); }}
      onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setDrag(false); }}
      onDrop={(event) => { event.preventDefault(); setDrag(false); upload(event.dataTransfer.files[0]); }}>
      <input ref={picker} type="file" accept=".csv,.xlsx,.xls,.json,.parquet" hidden aria-label="Choose dataset file"
        onChange={(event) => { const selected = event.target.files[0]; event.target.value = ""; upload(selected); }} />
      <div className="dropzone-icon">{file ? <LoaderCircle className="animate-spin" size={22} /> : <FileUp size={22} strokeWidth={1.55} />}</div>
      {file ? <div role="status">
        <h2>{progress >= 100 ? "Preparing dataset" : "Uploading dataset"}</h2><p>{file}</p>
        <progress className="upload-meter" max="100" value={progress < 100 ? progress : undefined} aria-label="Upload progress" />
      </div> : <>
        <h2>Drop your dataset here</h2><p>Upload a file to preview and analyze its contents.</p>
        <button type="button" className="button primary" onClick={() => picker.current.click()}><Plus size={15} /> Choose file</button>
        <p className="file-types">CSV · Excel · JSON · Parquet</p>
      </>}
    </div>
    {error && <div className="error-banner mt-3" role="alert"><AlertCircle size={15} />{error}</div>}
    <div className="intake-links">
      {[
        ["/datasets", Database, "Browse datasets", "Preview and check quality"],
        ["/model", Layers3, "Connect tables", "Build a dataset model"],
        ["/dashboard", LineChart, "Open dashboard", "Explore charts and statistics"],
      ].map(([path, Icon, title, copy]) => <Link className="workflow-link" key={path} to={path}>
        <Icon size={17} strokeWidth={1.6} /><div><strong>{title}</strong><small>{copy}</small></div><ArrowUpRight size={13} /></Link>)}
    </div>
    <p className="intake-note"><ShieldCheck size={14} /> Your datasets are scoped to this workspace.</p>
  </div>;
}
