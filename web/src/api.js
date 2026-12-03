// Thin client for the model server. Every failure becomes an Error with a message a researcher can read.
const BASE = (import.meta.env && import.meta.env.VITE_API_BASE) || "";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function call(path, options = {}) {
  let res;
  try {
    res = await fetch(BASE + path, options);
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new ApiError("Cannot reach the server. Is it running (python -m epimodelstudio_api)?", 0);
  }
  let body = null;
  try {
    body = await res.json();
  } catch {
    /* not JSON */
  }
  if (!res.ok) throw new ApiError((body && body.error) || `The server answered with status ${res.status}.`, res.status);
  return body;
}

const post = (path, doc, signal) =>
  call(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(doc), signal });

export const api = {
  health: () => call("/api/health"),
  templates: () => call("/api/templates"),
  glossary: () => call("/api/glossary"),
  advisorQuestions: () => call("/api/advisor"),
  advise: (answers) => post("/api/advisor/recommend", { answers }),
  template: (name) => call(`/api/templates/${encodeURIComponent(name)}`),
  validate: (doc, signal) => post("/api/models/validate", doc, signal),
  /** The compartment diagram as a file (png or svg), drawn by the server. Resolves to a Blob. */
  diagram: async (doc, format) => {
    let res;
    try {
      res = await fetch(`${BASE}/api/models/diagram?format=${format}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(doc) });
    } catch {
      throw new ApiError("Cannot reach the server. Is it running (python -m epimodelstudio_api)?", 0);
    }
    if (!res.ok) {
      let body = null;
      try { body = await res.json(); } catch { /* not JSON */ }
      throw new ApiError((body && body.error) || `The server answered with status ${res.status}.`, res.status);
    }
    return res.blob();
  },
  submit: (doc) => post("/api/analyses", doc),
  analysis: (id) => call(`/api/analyses/${id}`),
  remove: (id) => call(`/api/analyses/${id}`, { method: "DELETE" }),
  fileUrl: (id, name) => `${BASE}/api/analyses/${id}/files/${name}`,
};
