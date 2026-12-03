// Pure functions that edit a model (the "model" section of a model file). They never mutate their input and never talk to the server:
// the server stays the only judge of whether a model is valid; these functions only keep the edits consistent
// (renaming a compartment renames it in every flow, deleting one deletes its flows, and so on).

export const FUNCTIONS = ["exp", "log", "sqrt", "sin", "cos", "tan", "tanh", "abs", "min", "max"];
export const CONSTANTS = ["N", "pi"];
export const TIME_UNITS = ["unspecified", "hour", "day", "week", "month", "year"];
export const POP_UNITS = ["unspecified", "people", "individuals", "animals", "proportion"];
export const OUTSIDE = "__out__";           // prefix of the canvas markers that stand for "outside the system" (births, deaths, migration): one per flow
export const isOutside = (id) => typeof id === "string" && id.startsWith(OUTSIDE);
export const PX_PER_UNIT = 80;              // canvas pixels per diagram unit (the report's diagram uses units; a box is 1.2 units wide)

const NAME = /^[A-Za-z_][A-Za-z0-9_]*$/;
const TOKEN = /(?<![A-Za-z0-9_.])[A-Za-z_][A-Za-z0-9_]*/g;
const clone = (x) => JSON.parse(JSON.stringify(x));

export function emptyModel() {
  return {
    name: "New model",
    compartments: ["S", "I", "R"],
    parameters: { beta: 0.5, gamma: 0.2 },
    flows: [
      { src: "S", dst: "I", rate: "beta*S*I", infection: true },
      { src: "I", dst: "R", rate: "gamma*I", infection: false },
    ],
    infected: ["I"],
    init: { S: 0.99, I: 0.01, R: 0 },
    t_end: 100,
  };
}

/** A canvas with nothing on it: the researcher adds compartments and draws the arrows. */
export function blankModel() {
  return { name: "New model", compartments: [], parameters: {}, flows: [], infected: [], init: {}, t_end: 100 };
}

export function validName(n) {
  return typeof n === "string" && NAME.test(n) && !CONSTANTS.includes(n) && !FUNCTIONS.includes(n) && !/^N_T\d*$/.test(n);
}

export function uniqueName(base, taken) {
  const t = new Set(taken);
  if (!t.has(base)) return base;
  let i = 1;
  while (t.has(`${base}${i}`)) i++;
  return `${base}${i}`;
}

/** Names that appear in a rate expression and could be parameters or compartments (functions, constants and numbers are skipped). */
export function namesIn(rate) {
  const out = [];
  for (const m of String(rate || "").matchAll(TOKEN)) {
    if (!FUNCTIONS.includes(m[0]) && !CONSTANTS.includes(m[0]) && !out.includes(m[0])) out.push(m[0]);
  }
  return out;
}

export function missingParameters(model) {
  const known = new Set([...model.compartments, ...Object.keys(model.parameters)]);
  const out = [];
  for (const f of model.flows) for (const n of namesIn(f.rate)) if (!known.has(n) && !out.includes(n)) out.push(n);
  return out;
}

export function unusedParameters(model) {
  const used = new Set(model.flows.flatMap((f) => namesIn(f.rate)));
  return Object.keys(model.parameters).filter((p) => !used.has(p));
}

export function addMissingParameters(model, value = 0.1) {
  const m = clone(model);
  for (const n of missingParameters(model)) if (validName(n)) m.parameters[n] = value;
  return m;
}

function replaceWord(text, from, to) {
  return String(text).replace(new RegExp(`(?<![A-Za-z0-9_.])${from}(?![A-Za-z0-9_])`, "g"), to);
}

// ------------------------------------------------------------------------------------------------ compartments
export function addCompartment(model, pos) {
  const m = clone(model);
  const name = uniqueName("X", [...m.compartments, ...Object.keys(m.parameters)]);
  m.compartments.push(name);
  m.init[name] = 0;
  if (m.positions || pos) {
    m.positions = { ...(m.positions || autoPositions(model)), [name]: pos ? [pos[0], pos[1]] : nextFreePosition(m) };
  }
  return { model: m, name };
}

export function removeCompartment(model, name) {
  const m = clone(model);
  m.compartments = m.compartments.filter((c) => c !== name);
  m.flows = m.flows.filter((f) => f.src !== name && f.dst !== name);
  m.infected = m.infected.filter((c) => c !== name);
  delete m.init[name];
  if (m.positions) delete m.positions[name];
  return m;
}

export function renameCompartment(model, from, to) {
  if (from === to) return { model, error: null };
  if (!validName(to)) return { model, error: `"${to}" is not a valid name: use letters, digits and underscores, starting with a letter (N, pi and function names are reserved).` };
  if (model.compartments.includes(to) || to in model.parameters) return { model, error: `"${to}" is already used.` };
  const m = clone(model);
  m.compartments = m.compartments.map((c) => (c === from ? to : c));
  m.flows = m.flows.map((f) => ({
    ...f,
    src: f.src === from ? to : f.src,
    dst: f.dst === from ? to : f.dst,
    rate: replaceWord(f.rate, from, to),
  }));
  m.infected = m.infected.map((c) => (c === from ? to : c));
  m.init = Object.fromEntries(Object.entries(m.init).map(([k, v]) => [k === from ? to : k, v]));
  if (m.positions) m.positions = Object.fromEntries(Object.entries(m.positions).map(([k, v]) => [k === from ? to : k, v]));
  return { model: m, error: null };
}

export function setInfected(model, name, on) {
  const m = clone(model);
  m.infected = m.infected.filter((c) => c !== name);
  if (on) m.infected = m.compartments.filter((c) => c === name || m.infected.includes(c));
  return m;
}

export function setInit(model, name, value) {
  const m = clone(model);
  m.init[name] = value;
  return m;
}

// ------------------------------------------------------------------------------------------------ flows
function suggestedRate(model, src, dst) {
  const taken = [...model.compartments, ...Object.keys(model.parameters)];
  if (src === null) return { param: uniqueName(`Lambda_${dst}`, taken), value: 0.01, rate: null };
  if (dst === null) return { param: uniqueName(`mu_${src}`, taken), value: 0.01, rate: `*${src}` };
  return { param: uniqueName(`r_${src}_${dst}`, taken), value: 0.1, rate: `*${src}` };
}

/** Add a flow between two compartments (null = outside). A new parameter is created so the flow is valid straight away. */
export function addFlow(model, src, dst) {
  if (src === dst) return { model, index: -1, error: src === null ? "A flow needs at least one end inside the model." : "A flow from a compartment to itself does nothing." };
  const m = clone(model);
  const s = suggestedRate(m, src, dst);
  m.parameters[s.param] = s.value;
  m.flows.push({ src, dst, rate: s.rate === null ? s.param : `${s.param}${s.rate}`, infection: false });
  return { model: m, index: m.flows.length - 1, error: null };
}

/** A flow between `anchor` and a compartment created on the spot: direction "out" is anchor -> new, "in" is new -> anchor. */
export function addFlowWithNew(model, anchor, direction) {
  const { model: m1, name } = addCompartment(model);
  const r = direction === "out" ? addFlow(m1, anchor, name) : addFlow(m1, name, anchor);
  return { model: r.model, index: r.index, name, error: r.error };
}

export function updateFlow(model, index, patch) {
  const m = clone(model);
  m.flows[index] = { ...m.flows[index], ...patch };
  if (m.flows[index].label === "") delete m.flows[index].label;
  return m;
}

export function removeFlow(model, index) {
  const m = clone(model);
  m.flows.splice(index, 1);
  return m;
}

// ------------------------------------------------------------------------------------------------ parameters
/** A parameter entry in the file is a bare number or an object (value or duration, with unit, label, bounds, source). */
export function paramView(entry) {
  if (typeof entry === "number") return { mode: "value", value: entry, unit: "", label: "", duration: "", durationUnit: "", min: "", max: "", source: "" };
  const e = entry || {};
  return {
    mode: "duration" in e ? "duration" : "value",
    value: e.value ?? "", unit: e.unit ?? "", label: e.label ?? "", duration: e.duration ?? "", durationUnit: e.duration_unit ?? "",
    min: e.min ?? "", max: e.max ?? "", source: e.source ?? "",
  };
}

/** The inverse of paramView: the smallest entry that says the same thing (a bare number when nothing else is set). */
export function paramEntry(v) {
  const o = {};
  if (v.mode === "duration") {
    o.duration = v.duration;
    if (v.durationUnit) o.duration_unit = v.durationUnit;
  } else {
    o.value = v.value;
    if (v.unit) o.unit = v.unit;
  }
  if (v.label) o.label = v.label;
  if (v.min !== "") o.min = v.min;
  if (v.max !== "") o.max = v.max;
  if (v.source) o.source = v.source;
  const keys = Object.keys(o);
  return keys.length === 1 && keys[0] === "value" && typeof o.value === "number" ? o.value : o;
}

export function setParameter(model, name, view) {
  const m = clone(model);
  m.parameters[name] = paramEntry(view);
  return m;
}

export function addParameter(model) {
  const m = clone(model);
  m.parameters[uniqueName("p", [...m.compartments, ...Object.keys(m.parameters)])] = 0.1;
  return m;
}

export function removeParameter(model, name) {
  const m = clone(model);
  delete m.parameters[name];
  return m;
}

export function renameParameter(model, from, to) {
  if (from === to) return { model, error: null };
  if (!validName(to)) return { model, error: `"${to}" is not a valid name: use letters, digits and underscores, starting with a letter.` };
  if (model.compartments.includes(to) || to in model.parameters) return { model, error: `"${to}" is already used.` };
  const m = clone(model);
  m.parameters = Object.fromEntries(Object.entries(m.parameters).map(([k, v]) => [k === from ? to : k, v]));
  m.flows = m.flows.map((f) => ({ ...f, rate: replaceWord(f.rate, from, to) }));
  if (m.sweep === from) m.sweep = to;
  return { model: m, error: null };
}

// ------------------------------------------------------------------------------------------------ layout
export function autoPositions(model) {
  // diagram units, y up. Compartments joined by flows form one chain drawn as one row; separate chains (people, mosquitoes) get their own
  // rows, and a compartment with no flow to another compartment (a reservoir) joins the main row. Same rule as the report's diagram.
  const cs = model.compartments;
  const parent = Object.fromEntries(cs.map((c) => [c, c]));
  const find = (c) => { while (parent[c] !== c) { parent[c] = parent[parent[c]]; c = parent[c]; } return c; };
  for (const f of model.flows) if (f.src && f.dst && parent[f.src] !== undefined && parent[f.dst] !== undefined) parent[find(f.src)] = find(f.dst);
  const groups = new Map();
  for (const c of cs) { const r = find(c); if (!groups.has(r)) groups.set(r, []); groups.get(r).push(c); }
  let rows = [...groups.values()];
  const chains = rows.filter((g) => g.length > 1);
  if (chains.length) {
    for (const g of rows) if (g.length === 1) chains[0].push(g[0]);
    chains.forEach((g) => g.sort((a, b) => cs.indexOf(a) - cs.indexOf(b)));
    rows = chains;
  }
  const gap = model.flows.some((f) => !f.src || !f.dst) ? 5.2 : 2.6;      // room for the arrows from and to outside
  const pos = {};
  rows.forEach((g, r) => g.forEach((c, i) => { pos[c] = [i * 2.5, r === 0 ? 0 : -r * gap]; }));
  return pos;
}

function nextFreePosition(m) {
  const xs = Object.values(m.positions || {}).map((p) => p[0]);
  return [xs.length ? Math.max(...xs) + 2.5 : 0, 0];
}

export const toPx = ([x, y]) => ({ x: x * PX_PER_UNIT, y: -y * PX_PER_UNIT });
export const fromPx = ({ x, y }) => [Math.round((x / PX_PER_UNIT) * 1000) / 1000, Math.round((-y / PX_PER_UNIT) * 1000) / 1000 + 0];

export function setPositions(model, nodes) {
  const m = clone(model);
  const pos = { ...(m.positions || autoPositions(model)) };
  for (const n of nodes) if (m.compartments.includes(n.id)) pos[n.id] = fromPx(n.position);
  m.positions = pos;
  return m;
}

// ------------------------------------------------------------------------------------------------ canvas view
/** Nodes and edges for React Flow. Flow i becomes edge "f<i>". A flow that starts or ends outside the model gets its own small marker
 *  "__out__<i>" next to the compartment it touches (above for inflows, below for outflows), so arrows never pile into one spot. */
export function toGraph(model) {
  const pos = model.positions || autoPositions(model);
  const nodes = model.compartments.map((c, i) => ({
    id: c,
    type: "compartment",
    position: toPx(pos[c] || [i * 2.5, 0]),
    data: { name: c, infected: model.infected.includes(c) },
  }));
  const at = Object.fromEntries(nodes.map((n) => [n.id, n.position]));
  const slots = {};
  const outsideFor = (i, comp, kind) => {
    const key = comp + "|" + kind;
    const k = (slots[key] = (slots[key] ?? -1) + 1);
    const dx = k === 0 ? 0 : (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 110;
    const base = at[comp] || { x: 0, y: 0 };
    const id = `${OUTSIDE}${i}`;
    nodes.push({ id, type: "outside", position: { x: base.x + 35 + dx, y: base.y + (kind === "in" ? -120 : 150) }, data: {}, deletable: false });
    return id;
  };
  const count = {}, seen = {};
  const ends = model.flows.map((f, i) => [f.src ?? outsideFor(i, f.dst, "in"), f.dst ?? outsideFor(i, f.src, "out")]);
  ends.forEach(([s, t]) => { const key = [s, t].sort().join("|"); count[key] = (count[key] ?? 0) + 1; });
  const edges = model.flows.map((f, i) => {
    const [s, t] = ends[i];
    const key = [s, t].sort().join("|");
    const k = (seen[key] = (seen[key] ?? -1) + 1);
    return {
      id: `f${i}`, source: s, target: t, type: "flow",
      data: { index: i, rate: f.rate, infection: !!f.infection, label: f.label || "", parallel: k, count: count[key], reversed: s > t },
    };
  });
  return { nodes, edges };
}

/** What the server receives: the file format with only the model section (the server computes the hash itself). */
export function toDoc(model) {
  return { schema: "epimodel-model/2", model: clone(model) };
}

/** Accept a model file, a bare model section, or the server's answer; return the model section or throw a readable error. */
export function modelFromAny(obj) {
  const m = obj && typeof obj === "object" && obj.model && typeof obj.model === "object" ? obj.model : obj;
  if (!m || typeof m !== "object" || !Array.isArray(m.compartments) || !Array.isArray(m.flows) || typeof m.parameters !== "object") {
    throw new Error("This does not look like a model file (it needs compartments, parameters and flows).");
  }
  const out = clone(m);
  out.init = out.init || {};
  out.infected = out.infected || [];
  out.flows = out.flows.map((f) => ({ src: f.src ?? null, dst: f.dst ?? null, rate: String(f.rate ?? ""), infection: !!f.infection, ...(f.label ? { label: f.label } : {}) }));
  return out;
}
