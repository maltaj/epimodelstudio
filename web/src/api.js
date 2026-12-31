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
  /** The first look at a data file: columns, kinds, first rows, a guess at the time column. */
  dataInspect: (csv) => post("/api/data/inspect", { csv }),
  /** The file read with a column mapping: the data record (only the mapped columns), a summary, notes and the suggested time unit. */
  dataRead: (csv, mapping, numeric_time_unit) => post("/api/data/read", { csv, mapping, numeric_time_unit }),
  /** What a fit would do, checked without running it: how the data are read, the quantities that can be fitted, the time budget. */
  fitPreview: (job, signal) => post("/api/fits/preview", job, signal),
  fitSubmit: (job) => post("/api/fits", job),
  fitRestore: (model, record) => post("/api/fits/restore", { model, record }),
  fit: (id) => call(`/api/fits/${id}`),
  fitRemove: (id) => call(`/api/fits/${id}`, { method: "DELETE" }),
  fitFileUrl: (id, name) => `${BASE}/api/fits/${id}/files/${name}`,
  fitFile: (id, name) => call(`/api/fits/${id}/files/${name}`),
  submit: (doc) => post("/api/analyses", doc),
  analysis: (id) => call(`/api/analyses/${id}`),
  remove: (id) => call(`/api/analyses/${id}`, { method: "DELETE" }),
  fileUrl: (id, name) => `${BASE}/api/analyses/${id}/files/${name}`,
};
