import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

const WorkspaceContext = createContext(null);

export const plainTitle = (text, limit = 65) => text
  .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
  .replace(/\*\*|\x60|^#+\s+/gm, "")
  .replace(/\s+/g, " ")
  .trim()
  .slice(0, limit);

export function useStored(key, fallback) {
  const [value, setValue] = useState(() => {
    try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
  });
  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
  }, [key, value]);
  return [value, setValue];
}

export function WorkspaceProvider({ children }) {
  const [theme, setTheme] = useStored("insight-theme", "dark");
  const [threads, setThreads] = useStored("insight-threads", []);
  const [saved, setSaved] = useStored("insight-saved", []);
  const [session, setSession] = useStored("insight-session", "default");
  const [evidence, setEvidence] = useState(null);
  const [notice, setNotice] = useState("");
  const timer = useRef();
  const notify = useCallback((message) => {
    setNotice(message);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setNotice(""), 3500);
  }, []);
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => { document.documentElement.dataset.theme = theme; }, [theme]);

  const rememberThread = useCallback((datasetId, id, title, parent) => {
    setThreads((current) => {
      const existing = current.find((thread) => thread.datasetId === datasetId && thread.id === id);
      return [{ datasetId, id, title: existing?.title || plainTitle(title), parent: existing?.parent || parent },
        ...current.filter((thread) => thread !== existing)].slice(0, 40);
    });
  }, [setThreads]);

  const saveAnswer = useCallback((datasetId, sessionId, answer) => {
    setSaved((current) => current.some((item) => item.id === answer.id)
      ? current.filter((item) => item.id !== answer.id)
      : [{ id: answer.id, datasetId, sessionId, title: plainTitle(answer.content, 75), content: answer.content },
        ...current].slice(0, 60));
  }, [setSaved]);

  const clearDatasetWorkspace = useCallback((id) => {
    setThreads((current) => current.filter((thread) => thread.datasetId !== id));
    setSaved((current) => current.filter((item) => item.datasetId !== id));
    setEvidence((current) => current?.datasetId === id ? null : current);
  }, [setThreads, setSaved]);

  return <WorkspaceContext.Provider value={{ theme, setTheme, threads, rememberThread, session, setSession,
    saved, saveAnswer, clearDatasetWorkspace, evidence, setEvidence, notice, notify }}>{children}</WorkspaceContext.Provider>;
}

export const useWorkspace = () => useContext(WorkspaceContext);
