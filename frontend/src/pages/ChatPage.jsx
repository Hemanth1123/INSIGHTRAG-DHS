import { lazy, memo, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertCircle, ArrowDownToLine, ArrowRight, ArrowUp, Bookmark, Box, LineChart,
  Check, Copy, Database, FilePlus2, GitBranch, LoaderCircle, MessageSquare, Pencil, RefreshCw, Sparkles, ThumbsDown, ThumbsUp, Trash2,
} from "lucide-react";
import { branchConversation, clearChatHistory, getChatHistory, getChatSuggestions, getDatasetStatus, sendChatMessage, uploadDataset } from "../api/client.js";
import ChartCard from "../components/ChartCard.jsx";
import { useDataset } from "../context/DatasetContext.jsx";
import { plainTitle, useStored, useWorkspace } from "../context/WorkspaceContext.jsx";
import { downloadCsv, downloadFile } from "../utils/export.js";

const RichMarkdown = lazy(() => import("../components/RichMarkdown.jsx"));
const richContent = /\x60{3}|\$\$|\$(?=\S)[^$\n]{1,180}\$(?!\w)/;
const dateLabel = (value) => value ? new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
const statusLabels = { verified: "Verified calculation", interpreted: "Calculation with an assumption", contextual: "Contextual answer", unresolved: "Needs clarification" };
const markdownComponents = {
  table: ({ children }) => <div className="data-grid"><table>{children}</table></div>,
};

function ReplyMarkdown({ text }) {
  const plain = <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>{text}</ReactMarkdown>;
  return <div className="markdown break-words">{richContent.test(text)
    ? <Suspense fallback={plain}><RichMarkdown components={markdownComponents}>{text}</RichMarkdown></Suspense>
    : plain}</div>;
}

function ReplyActions({ message, onAction, isSaved, feedback }) {
  const actions = [
    [Copy, "Copy answer", "copy"], [RefreshCw, "Regenerate answer", "retry"],
    [GitBranch, "Branch conversation", "branch"], [Bookmark, "Save analysis", "save", isSaved],
    [ArrowDownToLine, "Export answer", "export"], [ThumbsUp, "Mark helpful", "up", feedback === "up"],
    [ThumbsDown, "Mark unhelpful", "down", feedback === "down"],
  ];
  return <div className="message-action-row" aria-label="Answer actions">
    {actions.map(([Icon, label, action, pressed]) => <button type="button" className="icon-button" key={action}
      aria-label={label} title={label} aria-pressed={pressed} onClick={() => onAction(action, message)}><Icon size={14} /></button>)}
  </div>;
}

const Message = memo(function Message({ message, onAction, isSaved, feedback }) {
  const user = message.role === "user";
  return <article className={"chat-message" + (user ? " user-message" : "")}>
    {!user && <span className="assistant-mark"><Sparkles size={15} strokeWidth={1.6} /></span>}
    <div className="message-content">
      <div className="message-heading"><strong>{user ? "You" : "AI analyst"}</strong>
        {!user && message.evidence && <span className="status-pill"><span className={"status-dot " + (message.evidence.status === "verified" ? "ready" : "")} />
          {statusLabels[message.evidence.status] || message.evidence.status}</span>}<small>{dateLabel(message.timestamp)}</small>
        {user && <button type="button" className="icon-button small" aria-label="Edit previous prompt" title="Edit as a new prompt" onClick={() => onAction("edit", message)}><Pencil size={13} /></button>}</div>
      {user ? <p className="whitespace-pre-wrap break-words">{message.content}</p> : <ReplyMarkdown text={message.content} />}
      {message.key_findings?.length > 0 && <ul className="list-disc pl-5 text-xs text-ink-300">{message.key_findings.map((item, index) => <li key={index}>{item}</li>)}</ul>}
      {message.numerical_results && <dl className="message-metrics">{Object.entries(message.numerical_results).map(([label, value]) =>
        <div key={label} className="panel p-2.5"><dt className="text-ink-500 text-[10px]">{label}</dt><dd className="font-semibold">{value == null ? "Unavailable" : String(value)}</dd></div>)}</dl>}
      {message.chart && <ChartCard chart={message.chart} title={message.chart.layout?.title?.text || "Visualization"} />}
      {message.table?.rows?.length > 0 && <div className="data-grid max-h-72"><table><thead><tr>{message.table.columns.map((col) => <th scope="col" key={col}>{col}</th>)}</tr></thead>
        <tbody>{message.table.rows.map((row, index) => <tr key={index}>{message.table.columns.map((col) =>
          <td key={col}>{row[col] == null ? "—" : typeof row[col] === "object" ? JSON.stringify(row[col]) : String(row[col])}</td>)}</tr>)}</tbody></table></div>}
      {message.warnings?.length > 0 && <div className="error-banner"><AlertCircle size={14} />{message.warnings.join(" ")}</div>}
      {message.evidence?.operation && <details className="panel p-2.5 text-xs">
        <summary className="cursor-pointer text-ink-300">Calculation evidence{message.evidence.cache_hit ? " · Cached" : ""}</summary>
        <dl>{Object.entries(message.evidence.operation).filter(([, value]) => value != null).map(([label, value]) => <div className="definition-row" key={label}>
          <dt>{label.replaceAll("_", " ")}</dt><dd>{typeof value === "object" ? JSON.stringify(value) : String(value)}</dd></div>)}</dl>
      </details>}
      {message.used_chunks?.length > 0 && <details className="panel p-2.5 text-xs"><summary>Data sources ({message.used_chunks.length})</summary>
        {message.used_chunks.map((source, index) => <p key={index} className="mt-2 whitespace-pre-wrap text-ink-300">{source}</p>)}</details>}
      {!user && <ReplyActions message={message} onAction={onAction} isSaved={isSaved} feedback={feedback} />}
    </div>
  </article>;
});

function nextPrompts(message) {
  const operation = message?.evidence?.operation;
  if (!operation) return [];
  const prompts = [];
  if (["group", "rank"].includes(operation.kind)) prompts.push("Show that as a bar chart");
  if (["metric", "group", "rank", "compare"].includes(operation.kind) && operation.target && operation.agg !== "median") prompts.push("And the median?");
  if (operation.filters?.length) prompts.push("Count rows with the same filters");
  return prompts;
}

function Chat({ dataset, session }) {
  const { datasets, setDataset } = useDataset();
  const { setSession, notify, setEvidence, rememberThread, saveAnswer, saved } = useWorkspace();
  const [feedback, setFeedback] = useStored("insight-feedback", {});
  const [messages, setMessages] = useState([]);
  const [suggestions, setSuggestions] = useState([]);
  const [status, setStatus] = useState(null);
  const [input, setInput] = useState("");
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const active = useRef(null);
  const composer = useRef(null);
  const attachment = useRef(null);
  const bottom = useRef(null);
  const log = useRef(null);
  const stick = useRef(true);
  const id = dataset.dataset_id;
  const lastAssistant = messages.findLast((message) => message.role === "assistant");
  const follow = nextPrompts(lastAssistant);

  useEffect(() => {
    let live = true;
    let timer;
    getChatHistory(id, session).then((history) => {
      if (!live) return;
      setMessages((current) => current.length ? current : history);
      const reply = history.findLast((message) => message.role === "assistant");
      if (reply) setEvidence({ datasetId: id, evidence: reply.evidence, sources: reply.used_chunks,
        question: history.findLast((message) => message.role === "user")?.content });
    }).catch(() => {});
    getChatSuggestions(id).then((value) => { if (live) setSuggestions(value.suggestions); }).catch(() => {});
    async function checkStatus() {
      try {
        const value = await getDatasetStatus(id);
        if (!live) return;
        setStatus(value);
        if (!value.indexed && !["failed", "ready"].includes(value.status)) timer = setTimeout(checkStatus, 5000);
      } catch {}
    }
    checkStatus();
    return () => { live = false; clearTimeout(timer); active.current?.abort(); setEvidence(null); };
  }, [id, session, setEvidence]);

  useEffect(() => { if (stick.current) bottom.current?.scrollIntoView({ block: "nearest" }); }, [messages, pending, draft]);

  const send = useCallback(async (question) => {
    const text = question.trim();
    if (!text || active.current) return;
    const controller = new AbortController();
    active.current = controller;
    let out = "";
    let frame;
    stick.current = true;
    setInput("");
    setError("");
    setPending("Analyzing dataset");
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: "user", content: text, timestamp: new Date().toISOString() }]);
    try {
      const result = await sendChatMessage(id, text, {
        sessionId: session, signal: controller.signal, onDelta(token) {
          out += token;
          if (frame === undefined) frame = requestAnimationFrame(() => { frame = undefined; if (!controller.signal.aborted) setDraft(out); });
        },
      });
      if (controller.signal.aborted) return;
      setMessages((current) => [...current, { ...result, id: result.message_id, role: "assistant", content: result.answer, timestamp: new Date().toISOString() }]);
      rememberThread(id, session, text);
      setEvidence({ datasetId: id, evidence: result.evidence, sources: result.used_chunks, question: text });
    } catch (err) {
      if (!controller.signal.aborted) { setError(err.message || "The analysis could not finish."); setInput(text); }
    } finally {
      cancelAnimationFrame(frame);
      active.current = null;
      if (!controller.signal.aborted) {
        setDraft("");
        setPending("");
        composer.current?.focus();
      }
    }
  }, [id, session, rememberThread, setEvidence]);

  const onAction = useCallback(async (action, message) => {
    if (action === "edit") { setInput(message.content); composer.current?.focus(); return; }
    if (action === "save") { saveAnswer(id, session, message); notify(saved.some((item) => item.id === message.id) ? "Analysis removed from saved" : "Analysis saved"); return; }
    if (action === "copy") {
      try { await navigator.clipboard.writeText(message.content); notify("Answer copied"); } catch { notify("Clipboard unavailable"); }
      return;
    }
    if (action === "export") {
      if (message.table?.rows?.length) downloadCsv("analysis.csv", message.table.columns, message.table.rows);
      else downloadFile("analysis.md", message.content, "text/markdown");
      notify("Analysis exported");
      return;
    }
    if (action === "up" || action === "down") {
      setFeedback((current) => ({ ...current, [message.id]: current[message.id] === action ? null : action }));
      notify("Feedback updated on this device");
      return;
    }
    if (active.current) return;
    if (action === "retry") {
      const position = messages.indexOf(message);
      const previous = messages.slice(0, position).findLast((item) => item.role === "user");
      if (previous) send(previous.content);
      return;
    }
    if (action === "branch") {
      try {
        const result = await branchConversation(id, session, message.id);
        rememberThread(id, result.session_id, "Branch · " + plainTitle(message.content, 45), session);
        setSession(result.session_id);
        notify("Conversation branched");
      } catch { setError("This reply could not be branched."); }
    }
  }, [id, session, messages, notify, rememberThread, saveAnswer, saved, send, setFeedback, setSession]);

  async function attach(file) {
    if (!file || active.current || pending) return;
    setPending("Importing attachment");
    setError("");
    try {
      const imported = await uploadDataset(file);
      setSession("default");
      setDataset(imported);
      notify("Attachment imported as the active dataset");
    } catch (err) { setError(err.response?.data?.detail || "The attachment could not be imported."); }
    finally { setPending(""); }
  }

  async function clear() {
    if (pending || !window.confirm("Clear this conversation?")) return;
    try { await clearChatHistory(id, session); setMessages([]); setEvidence(null); notify("Conversation cleared"); }
    catch { setError("Conversation could not be cleared."); }
  }

  return <div className="chat-page">
    <div className="chat-top"><div className="flex items-center gap-2 min-w-0"><span className="assistant-mark"><Sparkles size={16} /></span>
      <div className="min-w-0"><h1>AI analyst</h1><p className="truncate text-[10px] text-ink-500">{dataset.filename}</p></div></div>
      <div className="flex items-center gap-2">
        {status && <span className="status-pill"><span className={"status-dot " + (status.indexed ? "ready" : "")} />
          {status.indexed ? "Indexed" : status.status === "failed" ? "Index unavailable" : "Indexing"}</span>}
        <button className="icon-button" aria-label="Clear conversation" title="Clear conversation" disabled={!messages.length || Boolean(pending)} onClick={clear}><Trash2 size={16} /></button>
      </div></div>
    <div className="chat-scroll" ref={log} onScroll={() => { const el = log.current; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 95; }}>
      {!messages.length && <div className="chat-welcome">
        <span className="assistant-mark welcome-mark"><Sparkles size={22} /></span>
        <h2>What would you like to explore?</h2><p>Ask about this dataset, compare groups, or turn a result into a chart.</p>
        <div className="prompt-list">{suggestions.map((prompt, index) => <button className="prompt-option" key={prompt} disabled={Boolean(pending)} onClick={() => send(prompt)}>
          {index % 2 ? <LineChart size={16} /> : <Box size={16} />}<span className="flex-1">{prompt}</span><ArrowRight size={13} /></button>)}</div>
      </div>}
      <div className="chat-thread">{messages.map((message) => <Message key={message.id} message={message}
        onAction={onAction} isSaved={saved.some((item) => item.id === message.id)} feedback={feedback[message.id]} />)}
        {pending && <div className="chat-message" role="status"><span className="assistant-mark"><Sparkles size={15} /></span>
          <div className="message-content whitespace-pre-wrap break-words">{draft || <span className="inline-flex items-center gap-2 text-ink-300"><LoaderCircle size={15} className="animate-spin" />{pending}…</span>}</div></div>}
        {error && <div className="error-banner" role="alert"><AlertCircle size={15} />{error}</div>}
        {!pending && follow.length > 0 && <div className="flex flex-wrap gap-2">{follow.map((item) => <button key={item} className="button secondary" onClick={() => send(item)}>{item}<ArrowRight size={12} /></button>)}</div>}
        <div ref={bottom} />
      </div>
    </div>
    <footer className="composer-wrap"><form className="composer" onSubmit={(event) => { event.preventDefault(); send(input); }}>
      <textarea ref={composer} rows={1} maxLength={4000} value={input} aria-label="Ask a question" placeholder="Ask a question about your data…" disabled={Boolean(pending)}
        onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(input); }
        }} />
      <div className="composer-tools">
        <input ref={attachment} type="file" accept=".csv,.xlsx,.xls,.json,.parquet" hidden aria-label="Attach dataset"
          onChange={(event) => { const file = event.target.files[0]; event.target.value = ""; attach(file); }} />
        <button type="button" className="icon-button small" aria-label="Attach a dataset" title="Attach a dataset" disabled={Boolean(pending)} onClick={() => attachment.current.click()}><FilePlus2 size={16} /></button>
        <select aria-label="Chat dataset" value={id} disabled={Boolean(pending)} onChange={(event) => {
          setSession("default"); setDataset(datasets.find((item) => item.dataset_id === event.target.value));
        }}>{(datasets.length ? datasets : [dataset]).map((item) => <option key={item.dataset_id} value={item.dataset_id}>{item.filename}</option>)}</select>
        <button className="button primary" disabled={!input.trim() || Boolean(pending)} type="submit" aria-label="Send question"><ArrowUp size={16} /> Send</button>
      </div>
    </form></footer>
  </div>;
}

export default function ChatPage() {
  const { dataset } = useDataset();
  const { session } = useWorkspace();
  if (!dataset) return <div className="page-shell"><div className="chat-welcome"><span className="assistant-mark welcome-mark"><MessageSquare size={23} /></span>
    <h2>Ask your data.</h2><p>Choose a dataset to start a conversation with the AI analyst.</p>
    <div className="flex gap-2 mt-5"><Link to="/" className="button primary"><Database size={15} /> Import dataset</Link>
      <Link to="/datasets" className="button secondary">Browse datasets</Link></div></div></div>;
  return <Chat key={dataset.dataset_id + "/" + session} dataset={dataset} session={session} />;
}
