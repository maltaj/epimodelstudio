// Saved projects: kept in this browser (localStorage), nothing is sent to a server. A project is the model document plus the view layout
// (where the user dragged rate labels and "outside" markers). Results are not stored: they are recomputed when the project is opened.
const KEY = "epimodel.projects.v1";
export const MAX_PROJECTS = 50;
export const MAX_DOC_BYTES = 250000;
export const MAX_FIT_BYTES = 1000000;      // the data and the last fit of one project; a model alone stays within MAX_DOC_BYTES
export const MAX_FILE_BYTES = MAX_DOC_BYTES + MAX_FIT_BYTES + 50000;      // the largest project file the importer reads
let memory = null;      // used when the browser blocks storage, for this page visit only

function read() {
  try {
    const raw = localStorage.getItem(KEY);
    const obj = raw ? JSON.parse(raw) : { version: 1, items: {} };
    if (!obj || typeof obj !== "object" || typeof obj.items !== "object" || obj.items === null) return { version: 1, items: {} };
    return obj;
  } catch {
    return memory || { version: 1, items: {} };
  }
}

function write(store) {
  try {
    localStorage.setItem(KEY, JSON.stringify(store));
    memory = null;
  } catch (e) {
    memory = store;
    throw new Error("This browser would not save the project (storage is blocked or full). Use File > Export project to keep a copy as a file.");
  }
}

function newId() {
  return (globalThis.crypto && crypto.randomUUID) ? crypto.randomUUID() : "p" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
}

export const cleanLayout = (l) => {
  const labels = {}, markers = {};
  for (const [k, v] of Object.entries((l && l.labels) || {})) if (Array.isArray(v) && v.length === 2 && v.every(Number.isFinite)) labels[k] = [v[0], v[1]];
  for (const [k, v] of Object.entries((l && l.markers) || {})) if (v && Number.isFinite(v.x) && Number.isFinite(v.y)) markers[k] = { x: v.x, y: v.y };
  return { labels, markers };
};

// The fitting part of a project (step 9b): the data record (only the mapped columns), the column mapping, the fit specification, the settings and options, and the
// last fit record. Only these keys are kept, each must be a plain object; anything else is dropped, and a part that is too large is refused, never cut.
export const FIT_KEYS = ["data", "mapping", "spec", "settings", "options", "record", "confirmed"];
const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
export function cleanFit(f) {
  if (!isObj(f)) return null;
  const out = {};
  for (const k of FIT_KEYS) if (isObj(f[k])) out[k] = f[k];
  if (!Object.keys(out).length) return null;
  if (JSON.stringify(out).length > MAX_FIT_BYTES) throw new Error("The data and fit of this project are too large to keep in the browser (the limit is about 1 MB). Use File > Export project to keep a copy as a file.");
  return out;
}

/** Saved projects, newest first: [{id, name, saved_at, compartments, has_fit}] (no documents). */
export function listProjects() {
  return Object.values(read().items)
    .map((p) => ({ id: p.id, name: p.name, saved_at: p.saved_at, compartments: (p.doc?.model?.compartments || []).length, has_fit: !!p.fit }))
    .sort((a, b) => (a.saved_at < b.saved_at ? 1 : -1));
}

/** Save a project. With an existing id it replaces that project; otherwise it creates one. Returns the id. */
export function saveProject({ id = null, name, doc, layout, fit = null }) {
  const store = read();
  const text = JSON.stringify(doc);
  if (text.length > MAX_DOC_BYTES) throw new Error("This model is too large to save in the browser. Use File > Export project.");
  const cleanedFit = cleanFit(fit);
  const useId = id && store.items[id] ? id : newId();
  if (!store.items[useId] && Object.keys(store.items).length >= MAX_PROJECTS) throw new Error(`You can keep up to ${MAX_PROJECTS} projects here. Delete one first, or use File > Export project.`);
  store.items[useId] = { id: useId, name: String(name || "Untitled").slice(0, 200), saved_at: new Date().toISOString(), doc, layout: cleanLayout(layout), fit: cleanedFit };
  write(store);
  return useId;
}

const safeFit = (f) => { try { return cleanFit(f); } catch { return null; } };      // damaged storage never blocks opening the model

/** One project with its document, layout and fit, or null. */
export function loadProject(id) {
  const p = read().items[id];
  return p ? { id: p.id, name: p.name, saved_at: p.saved_at, doc: p.doc, layout: cleanLayout(p.layout), fit: safeFit(p.fit) } : null;
}

export function deleteProject(id) {
  const store = read();
  delete store.items[id];
  write(store);
}

/** Rename a saved project (its model name follows, as when saving under a new name). The saved time stays as it was. */
export function renameProject(id, name) {
  const store = read();
  const p = store.items[id];
  if (!p) throw new Error("That project is no longer saved.");
  const clean = String(name || "").trim().slice(0, 200);
  if (!clean) throw new Error("A project needs a name.");
  p.name = clean;
  if (p.doc && p.doc.model) p.doc.model.name = clean;
  write(store);
}

export function hasProject(id) {
  return !!(id && read().items[id]);
}

// Project files: a project on disk, for backup, moving to another computer or sending to a colleague.
// {format, version, name, saved_at, doc: <plain model document>, layout}. A plain model file (no wrapper) is still accepted by the importer.
export const FILE_FORMAT = "epimodel-project";
export function projectFile({ name, doc, layout, fit = null }) {
  const f = cleanFit(fit);
  return { format: FILE_FORMAT, version: 1, name: String(name || "Untitled").slice(0, 200), saved_at: new Date().toISOString(), doc, layout: cleanLayout(layout), ...(f ? { fit: f } : {}) };
}
/** Read a parsed JSON file. Returns {name, doc, layout, fit} for a project file, null for anything else (so the caller treats it as a plain model file). */
export function readProjectFile(obj) {
  if (!obj || typeof obj !== "object" || obj.format !== FILE_FORMAT) return null;
  if (obj.version !== 1) throw new Error("This project file was made by a newer version of the tool and cannot be opened here.");
  if (!obj.doc || typeof obj.doc !== "object") throw new Error("This project file has no model in it.");
  return { name: String(obj.name || "Untitled").slice(0, 200), doc: obj.doc, layout: cleanLayout(obj.layout), fit: cleanFit(obj.fit) };
}
export const fileNameFor = (name) => (String(name || "").replace(/[^A-Za-z0-9_-]+/g, "_") || "model") + ".json";
export function downloadBlob(blob, filename) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}
export const downloadJson = (obj, filename) => downloadBlob(new Blob([JSON.stringify(obj, null, 1)], { type: "application/json" }), filename);
export const diagramFileName = (name, format) => fileNameFor(name).replace(/\.json$/, "").replace(/_+$/, "") + "_diagram." + format;
