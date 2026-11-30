import axios from "axios";

// On Vercel, the frontend and backend share the same origin (e.g. myapp.vercel.app).
// Using an empty string means all /api/* calls are same-origin â€” no CORS needed.
// Override via VITE_API_BASE_URL env var if deploying frontend and backend separately.
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? "" : "https://dataset-explorer-two.vercel.app");

let workspaceKey;
function workspaceHeaders() {
  if (!workspaceKey) {
    try {
      workspaceKey = localStorage.getItem("de_workspace");
    } catch {
      // Keep the workspace usable for the current page if browser storage is blocked.
    }
    if (!/^[0-9a-f]{64}$/.test(workspaceKey || "")) {
      workspaceKey = Array.from(crypto.getRandomValues(new Uint8Array(32)), (byte) =>
        byte.toString(16).padStart(2, "0")
      ).join("");
      try {
        localStorage.setItem("de_workspace", workspaceKey);
      } catch {
        // The request still uses the in-memory workspace key.
      }
    }
  }
  return { "X-Workspace-Key": workspaceKey };
}

const client = axios.create({ baseURL: API_BASE_URL });
client.interceptors.request.use((config) => {
  config.headers.set(workspaceHeaders());
  return config;
});

export const uploadDataset = async (file, forModeling = false, onUploadProgress) => {
  const form = new FormData();
  form.append("file", file);
  const { data } = await client.post("/api/dataset/upload", form, {
    params: { for_modeling: forModeling },
    onUploadProgress,
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
};

export const createDatasetModel = async (model) => {
  const { data } = await client.post("/api/dataset/model", model);
  return data;
};

export const getCleaningReport = async (datasetId, signal) => {
  const { data } = await client.get(`/api/dataset/${datasetId}/cleaning-report`, { signal });
  return data;
};

async function* openEventStream(path, { signal, body } = {}) {
  const headers = { Accept: "text/event-stream", ...workspaceHeaders() };
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(API_BASE_URL + path, {
    headers, signal, method: body ? "POST" : "GET", body: body && JSON.stringify(body),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(typeof payload?.detail === "string" ? payload.detail : `Request failed (${response.status}).`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let lineParts = [];
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = decoder.decode(value, { stream: true }).split("\n");
      const remainder = lines.pop();
      for (const part of lines) {
        const line = lineParts.length ? lineParts.join("") + part : part;
        lineParts = [];
        if (!line.startsWith("data: ")) continue;
        const event = JSON.parse(line.slice(6));
        if (event.type === "error") throw new Error(event.error || "Analysis failed.");
        yield event;
      }
      if (remainder) lineParts.push(remainder);
    }
  } finally {
    void reader.cancel().catch(() => {});
  }
}

export const getEDA = async (datasetId, { signal, onEvent } = {}) => {
  let results;
  for await (const event of openEventStream(`/api/dataset/${datasetId}/eda?progressive=true`, { signal })) {
    if (event.type === "complete") return event.data;
    if (event.type === "insights") {
      if (!results) throw new Error("Received insights before chart results.");
      const keys = ["numerical_columns", "categorical_columns", "custom_analyses"];
      return {
        ...results,
        ...Object.fromEntries(keys.map((key) => [
          key,
          results[key].map((chart, index) => ({ ...chart, ai_insight: event.data[key][index] })),
        ])),
        correlation_insight: event.data.correlation_insight,
      };
    }
    if (event.type === "results") results = event.data;
    onEvent?.(event);
  }
  throw new Error("The analysis stream closed before results were complete.");
};

export const getExecutiveSummary = async (datasetId, signal) => {
  const { data } = await client.get(`/api/dataset/${datasetId}/executive-summary`, { signal });
  return data;
};

// --- Chat & RAG Endpoints ---
export const sendChatMessage = async (datasetId, message, { sessionId = "default", signal, onDelta } = {}) => {
  const body = { dataset_id: datasetId, message, session_id: sessionId };
  for await (const event of openEventStream("/api/chat/stream", { signal, body })) {
    if (event.type === "complete") return event.data;
    if (event.type === "delta") onDelta?.(event.text);
  }
  throw new Error("Chat closed before the answer was complete.");
};

export const getChatHistory = async (datasetId, sessionId = "default") => {
  const { data } = await client.get(`/api/chat/history/${datasetId}?session_id=${sessionId}`);
  return data;
};

export const clearChatHistory = async (datasetId, sessionId = "default") => {
  const { data } = await client.delete(`/api/chat/history/${datasetId}?session_id=${sessionId}`);
  return data;
};

export const getChatSuggestions = async (datasetId) => {
  const { data } = await client.get(`/api/chat/suggestions/${datasetId}`);
  return data;
};

export const getDatasetStatus = async (datasetId) => {
  const { data } = await client.get(`/api/dataset/${datasetId}/status`);
  return data;
};

export const deleteDataset = async (datasetId) => {
  const { data } = await client.delete(`/api/dataset/${datasetId}`);
  return data;
};

export default client;


export const getDatasetMetadata = async (id, signal) =>
  (await client.get("/api/dataset/" + id + "/metadata", { signal })).data;
export const getDatasetPreview = async (id, params, signal) =>
  (await client.get("/api/dataset/" + id + "/preview", { params, signal })).data;
export const getDatasetChart = async (id, params, signal) =>
  (await client.get("/api/dataset/" + id + "/chart", { params, signal })).data;
export const getColumnProfile = async (id, column, signal) =>
  (await client.get("/api/dataset/" + id + "/column-profile", { params: { column }, signal })).data;

export const branchConversation = async (datasetId, sessionId, messageId) =>
  (await client.post("/api/chat/branch", { dataset_id: datasetId, session_id: sessionId, message_id: messageId })).data;

export const getStudioCatalog = async (signal) => (await client.get("/api/studio/catalog", { signal })).data;
export const getStudioSource = async (source, signal) => (await client.post("/api/studio/source", source, { signal })).data;
export const getStudioRows = async (query, offset, signal) =>
  (await client.post("/api/studio/rows", query, { signal, params: { offset, limit: 100 } })).data;
export const renderStudioChart = async (query, signal) => (await client.post("/api/studio/render", query, { signal })).data;
export const exportStudioData = async (format, query) =>
  (await client.post("/api/studio/export/" + format, query, { responseType: "blob" })).data;
export const listStudioDashboards = async (signal) => (await client.get("/api/studio/dashboards", { signal })).data;
export const saveStudioDashboard = async (dashboard) => (await client.put("/api/studio/dashboards/" + dashboard.id, dashboard)).data;
export const deleteStudioDashboard = async (id) => (await client.delete("/api/studio/dashboards/" + id)).data;
