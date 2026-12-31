// Pure helpers for the Data tab (fitting, step 9c): turning what the researcher chose into the server's mapping, specification, settings and job,
// and deciding what still blocks a fit. No network and no React here, so each rule is tested on its own.
export const JOB_SCHEMA = "epimodelstudio-fit-job/1";
export const QUANTITIES = { new_infections: "New infections in each reporting period", cumulative_new_infections: "Cumulative new infections" };
/** The compartments a stock quantity adds up (“I+R+D” gives ["I","R","D"]); empty for a flow quantity. */
export const stockParts = (q) => (!q || q in QUANTITIES ? [] : String(q).split("+").map((x) => x.trim()).filter(Boolean));
/** Add or take away one compartment of a sum, written in the model's own order; the last one cannot be taken away. */
export function toggleCompartment(quantity, compartment, compartments) {
  const have = new Set(stockParts(quantity));
  if (have.has(compartment)) { if (have.size === 1) return quantity; have.delete(compartment); } else have.add(compartment);
  return compartments.filter((c) => have.has(c)).join("+");
}
export const NOISE = { negbin: "Negative binomial (counts that vary more than Poisson)", poisson: "Poisson (counts)", gaussian: "Gaussian (a measured quantity)" };
export const SCALES = { identity: "as it is", sqrt: "square root", log1p: "log(1 + x)" };
export const TIME_UNITS = ["hour", "day", "week", "month", "year"];

const num = (v) => typeof v === "number" && Number.isFinite(v);

/** A first mapping for an inspected file: the guessed time column and the first number column as one series of new infections. The researcher changes it. */
export function defaultMapping(inspect) {
  if (!inspect) return null;
  const time = inspect.time_column || (inspect.columns.find((c) => c.kind === "date") || inspect.columns[0] || {}).name || "";
  const first = inspect.columns.find((c) => c.kind === "number" && c.name !== time);
  return { time, series: first ? [{ column: first.name, name: first.name, quantity: "new_infections" }] : [] };
}

/** What is wrong with a mapping before it is sent (the server checks everything again). Empty when nothing is. */
export function mappingProblems(mapping, inspect) {
  const out = [];
  if (!mapping || !inspect) return ["Choose a file first."];
  const names = inspect.headers || [];
  if (!mapping.time || !names.includes(mapping.time)) out.push("Choose the column that holds the dates or times.");
  if (!mapping.series.length) out.push("Choose at least one column of counts.");
  const seen = new Set();
  for (const s of mapping.series) {
    if (!names.includes(s.column)) out.push(`The column \u201C${s.column}\u201D is not in the file.`);
    if (s.column === mapping.time) out.push(`\u201C${s.column}\u201D is the time column; it cannot also be a data column.`);
    if (!String(s.name || "").trim()) out.push("Every series needs a name.");
    if (seen.has(s.name)) out.push(`Two series are named \u201C${s.name}\u201D.`);
    seen.add(s.name);
    if (!String(s.quantity || "").trim()) out.push(`Say what \u201C${s.name}\u201D measures.`);
  }
  return out;
}

/** True when the time column holds plain numbers, so the researcher has to say what one step of it is (the server refuses otherwise). */
export const timeIsNumeric = (inspect, mapping) => !!inspect && !!mapping && (inspect.columns.find((c) => c.name === mapping.time) || {}).kind === "number";

/** A starting observation specification for the series of a data record: the quantity decides what must still be asked. */
export function defaultSpec(data, old = null) {
  const keep = Object.fromEntries(((old && old.series) || []).map((s) => [s.name, s]));
  return {
    series: ((data && data.series) || []).map((s) => keep[s.name] || { name: s.name, noise: "negbin", reporting_fraction: { value: 1, fit: false }, dispersion: { value: 0.1, fit: false } }),
    ...(old && old.origin ? { origin: old.origin } : {}),
  };
}

/** The spec with the time before the first row (model time zero lies this far before it): null switches it off, a patch changes it.
 *  A fitted origin carries min, max and start; a fixed one only its value, so the server never sees a bound beside a fixed number. */
export function withOrigin(spec, patch) {
  const { origin, ...rest } = spec;
  if (patch === null) return rest;
  const o = { value: 0, fit: false, ...(origin || {}), ...patch };
  if (!o.fit) return { ...rest, origin: { value: o.value, fit: false } };
  const value = o.value, max = o.max !== undefined ? o.max : Math.max(10, 2 * value);
  return { ...rest, origin: { value, fit: true, min: o.min !== undefined ? o.min : 0, max, start: o.start !== undefined ? o.start : Math.min(Math.max(value, 0), max) } };
}

/** The series of a spec with a new noise family: only the fields that belong to it are kept, so the server never sees a dispersion beside Poisson. */
export function withNoise(entry, noise) {
  const out = { name: entry.name, noise, reporting_fraction: entry.reporting_fraction };
  for (const k of ["anchor", "interval", "baseline", "population"]) if (entry[k] !== undefined) out[k] = entry[k];
  if (noise === "negbin") out.dispersion = entry.dispersion || { value: 0.1, fit: false };
  if (noise === "gaussian") { out.sigma = entry.sigma || { value: 1, fit: false }; out.scale = entry.scale || "identity"; }
  return out;
}

/** The "fit this" ticks of the Parameters panel and the initial-value ticks as the settings the server reads. A tick without finite bounds is left out. */
export function buildSettings(ticks = {}, initial = {}, extra = {}) {
  const clean = (e) => (e && num(e.min) && num(e.max) && num(e.start) ? { min: e.min, max: e.max, start: e.start } : null);
  const parameters = {}, init = {};
  for (const [k, e] of Object.entries(ticks)) if (e && e.on && clean(e)) parameters[k] = clean(e);
  for (const [k, e] of Object.entries(initial)) if (e && e.on && clean(e)) init[k] = clean(e);
  return { parameters, initial: init, n_starts: extra.n_starts || 8, seed: extra.seed ?? 1 };
}

/** The tick state kept in the project (`fit.settings`) back as {name: {on, min, max, start}} for the panels. */
export function ticksOf(settings, group) {
  return Object.fromEntries(Object.entries((settings && settings[group]) || {}).map(([k, e]) => [k, { on: true, ...e }]));
}

/** Suggested bounds and start for a parameter's current value: a factor of 10 each way, positive, with the value as the start. */
export function suggestBounds(value) {
  const v = Number(value);
  if (!(v > 0) || !Number.isFinite(v)) return { min: 0.001, max: 10, start: Number.isFinite(v) && v > 0 ? v : 1 };
  return { min: +(v / 10).toPrecision(3), max: +(v * 10).toPrecision(3), start: v };
}

/** The job document for the server. `modelDoc` is the model document; `fit` the project's fit part. */
export function buildJob(modelDoc, fit) {
  const job = { schema: JOB_SCHEMA, model: modelDoc, data: fit.data, spec: fit.spec, settings: fit.settings || {}, options: fit.options || {} };
  return job;
}

/** Everything that still stops a fit from starting, in plain words, in the order the tab shows them. Empty means the fit may run. */
export function blockers({ fit, preview, previewError, validationOk }) {
  const out = [];
  if (!validationOk) out.push("The model needs attention first (see Setup).");
  if (!fit || !fit.data) { out.push("Read a data file first."); return out; }
  if (!fit.spec || !fit.spec.series || !fit.spec.series.length) out.push("Describe how each series was measured.");
  if (previewError) { out.push(previewError); return out; }
  if (!preview) { out.push("Checking the data against the model\u2026"); return out; }
  const s = fit.settings || {};
  const nObsFit = (fit.spec.series || []).reduce((n, e) => n + ["reporting_fraction", "dispersion", "sigma"].filter((k) => e[k] && e[k].fit).length, 0);
  if (!Object.keys(s.parameters || {}).length && !Object.keys(s.initial || {}).length && !nObsFit) out.push("Tick at least one parameter or initial value to fit (Model tab, Parameters).");
  const c = fit.confirmed;
  if (!c || c.spec_sha256 !== preview.spec_sha256 || c.data_sha256 !== preview.data_sha256) out.push("Confirm how your data will be read.");
  return out;
}

/** Whether a fit record belongs to the model as it is now. A fit made for another model is shown, but marked, and its numbers are not used. */
export const isStale = (record, modelHash) => !!record && !!modelHash && record.hashes && record.hashes.model !== modelHash;

export function budgetText(seconds) {
  const s = Number(seconds);
  if (!num(s) || s <= 0) return "";
  if (s < 90) return `${Math.round(s)} seconds`;
  if (s < 5400) return `${Math.round(s / 60)} minutes`;
  return `${(s / 3600).toFixed(1).replace(/\.0$/, "")} hours`;
}

/** One line for a running fit from the server's progress record. */
export function progressText(p) {
  if (!p) return "Waiting for the server to start\u2026";
  const pct = num(p.fraction) ? ` (${Math.min(99, Math.round(p.fraction * 100))}%)` : "";
  return `${p.stage_label || p.stage || "Working"}${pct}${p.message ? ": " + p.message : ""}`;
}

// ---- Showing a finished fit (step 9d): everything below reads the saved fit record only, so it works after a reload.
const fmt = (x) => (Number.isFinite(x) ? (Math.abs(x) >= 1000 || (x !== 0 && Math.abs(x) < 0.001) ? x.toExponential(3) : String(+x.toPrecision(4))) : "n/a");
export const quantityName = (key) => (key === "origin" ? "time before the first row" : String(key).startsWith("init:") ? `${String(key).slice(5)} at time zero` : String(key).includes(":") ? String(key).replace(":", " \u2013 ").replace("reporting_fraction", "reporting fraction") : key);

/** The interval of one quantity in words. An open side is never written as a number. */
export function intervalText(iv, level) {
  if (!iv) return "no interval was computed";
  const pct = `${Math.round((level || 0.95) * 100)} %`;
  const lo = iv.lower_open ? null : iv.lower, hi = iv.upper_open ? null : iv.upper;
  if (lo === null && hi === null) return `${pct} interval: not determined by these data on either side`;
  if (lo === null) return `${pct} interval: up to ${fmt(hi)}; the lower side is not determined by these data`;
  if (hi === null) return `${pct} interval: from ${fmt(lo)}; the upper side is not determined by these data`;
  return `${pct} interval ${fmt(lo)} to ${fmt(hi)}`;
}

/** One row per fitted quantity: name, estimate, interval words, whether a side is open or the quantity sits at a bound. */
export function estimateRows(record) {
  if (!record || !record.estimate) return [];
  const atBound = new Set(((record.fit && record.fit.at_bound) || []).map((b) => (typeof b === "string" ? b : b.key)));
  const rows = Object.entries(record.estimate).map(([key, est]) => {
    const iv = (record.intervals || {})[key];
    return { key, name: quantityName(key), estimate: fmt(est), interval: intervalText(iv, record.level), open: !!iv && (iv.lower_open || iv.upper_open), atBound: atBound.has(key) };
  });
  const r0 = record.profile && record.profile.r0;
  if (r0 && r0.available && r0.complete) {
    rows.push({ key: "R0", name: "R0 (worked out from the others)", estimate: fmt(r0.estimate), interval: intervalText(r0, record.level), open: !!(r0.lower_open || r0.upper_open), atBound: false });
  }
  return rows;
}

/** One sentence per fitted rate, per day, with the interval when one was found and the mean time for a per-person leaving rate. */
export function rateLines(record) {
  const lvl = Math.round(((record && record.level) || 0.95) * 100);
  return ((record && record.rates) || []).map((r) => {
    let s = `${r.key} = ${fmt(r.per_day)} per day`;
    if (r.model_time_unit !== "day") s += ` (${fmt(r.estimate)} per ${r.model_time_unit}, the model's own unit)`;
    if (r.lower_per_day != null) s += `, ${lvl} % interval ${fmt(r.lower_per_day)} to ${fmt(r.upper_per_day)}`;
    else if (r.interval_open) s += ", interval not determined by these data on at least one side";
    if (r.mean_days != null) {
      s += `; mean time before leaving ${r.leaves} by this route ${fmt(r.mean_days)} days`;
      if (r.mean_days_lower != null) s += ` (${fmt(r.mean_days_lower)} to ${fmt(r.mean_days_upper)})`;
    }
    return s + ".";
  });
}

/** The range of R0 over the sampled sets, or null. It is a range over sets inside the likelihood region, not a profile interval. */
export function r0Text(record) {
  const r = record && record.region && record.region.r0;
  if (!r || !r.available) return null;
  return `R0 at the estimate ${fmt(r.estimate)}; over ${r.n_sets} parameter sets inside the ${Math.round((r.level || 0.95) * 100)} % region it ranges from ${fmt(r.lower)} to ${fmt(r.upper)}.`;
}

/** The identifiability result: verdict, what it does and does not say, the combinations that cannot be separated and the weakest direction. */
export function identSummary(record) {
  const i = record && record.identifiability;
  if (!i) return null;
  const combos = (d) => (d || []).map((x) => `${quantityName(x.key)} (${x.loading > 0 ? "+" : "\u2212"}${Math.abs(x.loading).toFixed(2)})`).join(", ");
  const est = i.estimate || {};
  return {
    label: i.label, verdict: i.verdict, statement: i.statement, stopped: i.status && i.status !== "complete" ? i.status : null,
    confounded: (est.confounded_directions || []).map((d) => combos(Array.isArray(d) ? d : d.direction)),
    weakest: est.weakest_direction ? { ratio: est.weakest_direction.ratio, combo: combos(est.weakest_direction.direction) } : null,
    notes: i.notes || [],
  };
}

/** What did not finish in a fit record: a stopped fit, interval, region or identifiability stage, in words. */
export function stoppedStages(record) {
  if (!record) return [];
  const out = [];
  for (const [k, label] of [["fit", "the optimiser"], ["profile", "the interval calculation"], ["region", "the sampling of the likelihood region"], ["identifiability", "the identifiability test"]]) {
    const st = record[k] && record[k].status;
    if (st && st !== "complete") out.push(`${label} (${st})`);
  }
  return out;
}

/** The checks of a record split into those that passed and those that did not. */
export function checkSummary(record) {
  const checks = (record && record.checks) || [];
  const failed = checks.filter((c) => String(c.status).toLowerCase() !== "pass");
  return { total: checks.length, passed: checks.length - failed.length, failed };
}
