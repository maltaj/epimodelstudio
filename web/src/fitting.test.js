import { describe, it, expect } from "vitest";
import { blockers, budgetText, buildJob, buildSettings, defaultMapping, defaultSpec, isStale, JOB_SCHEMA, mappingProblems, progressText, suggestBounds, ticksOf, timeIsNumeric, withNoise , stockParts, toggleCompartment, withOrigin } from "./fitting.js";

const inspect = {
  headers: ["date", "cases", "deaths", "region"], time_column: "date",
  columns: [{ name: "date", kind: "date" }, { name: "cases", kind: "number" }, { name: "deaths", kind: "number" }, { name: "region", kind: "text" }],
};

describe("mapping", () => {
  it("starts from the guessed time column and the first number column as new infections", () => {
    expect(defaultMapping(inspect)).toEqual({ time: "date", series: [{ column: "cases", name: "cases", quantity: "new_infections" }] });
    expect(defaultMapping(null)).toBeNull();
  });
  it("has no series when the file has no number column", () => {
    expect(defaultMapping({ headers: ["a"], time_column: "a", columns: [{ name: "a", kind: "text" }] }).series).toEqual([]);
  });
  it("names what is wrong with a mapping", () => {
    const ok = defaultMapping(inspect);
    expect(mappingProblems(ok, inspect)).toEqual([]);
    expect(mappingProblems({ ...ok, time: "" }, inspect)[0]).toMatch(/dates or times/);
    expect(mappingProblems({ ...ok, series: [] }, inspect)[0]).toMatch(/at least one column/);
    expect(mappingProblems({ ...ok, series: [{ column: "date", name: "d", quantity: "new_infections" }] }, inspect).join()).toMatch(/cannot also be a data column/);
    expect(mappingProblems({ ...ok, series: [{ column: "cases", name: "a", quantity: "x" }, { column: "deaths", name: "a", quantity: "x" }] }, inspect).join()).toMatch(/Two series are named/);
    expect(mappingProblems({ ...ok, series: [{ column: "cases", name: "a", quantity: "" }] }, inspect).join()).toMatch(/Say what/);
    expect(mappingProblems({ ...ok, series: [{ column: "zzz", name: "a", quantity: "x" }] }, inspect).join()).toMatch(/not in the file/);
  });
  it("knows when the time column is numeric", () => {
    expect(timeIsNumeric({ columns: [{ name: "week", kind: "number" }] }, { time: "week" })).toBe(true);
    expect(timeIsNumeric(inspect, { time: "date" })).toBe(false);
  });
});

describe("specification", () => {
  const data = { series: [{ name: "cases" }, { name: "deaths" }] };
  it("gives each series a negative binomial default and keeps earlier choices by name", () => {
    const first = defaultSpec(data);
    expect(first.series.map((s) => s.name)).toEqual(["cases", "deaths"]);
    expect(first.series[0].anchor).toBeUndefined();            // the anchor has no default: the researcher must say
    const edited = { series: [{ ...first.series[0], anchor: "end" }] };
    expect(defaultSpec(data, edited).series[0].anchor).toBe("end");
  });
  it("changing the noise keeps only the fields that belong to it", () => {
    const e = { name: "c", noise: "negbin", anchor: "start", reporting_fraction: { value: 1, fit: false }, dispersion: { value: 0.1, fit: false } };
    expect(withNoise(e, "poisson")).toEqual({ name: "c", noise: "poisson", anchor: "start", reporting_fraction: { value: 1, fit: false } });
    expect(withNoise(e, "gaussian").dispersion).toBeUndefined();
    expect(withNoise(e, "gaussian").sigma).toEqual({ value: 1, fit: false });
    expect(withNoise(withNoise(e, "gaussian"), "negbin").sigma).toBeUndefined();
  });
});

describe("settings", () => {
  it("keeps only ticked quantities with complete finite bounds", () => {
    const s = buildSettings({ beta: { on: true, min: 0.1, max: 2, start: 0.5 }, gamma: { on: false, min: 0.1, max: 2, start: 0.5 }, x: { on: true, min: "", max: 2, start: 1 } }, { I: { on: true, min: 1, max: 100, start: 10 } }, { n_starts: 4 });
    expect(s).toEqual({ parameters: { beta: { min: 0.1, max: 2, start: 0.5 } }, initial: { I: { min: 1, max: 100, start: 10 } }, n_starts: 4, seed: 1 });
  });
  it("reads ticks back from settings", () => {
    expect(ticksOf({ parameters: { beta: { min: 1, max: 2, start: 1.5 } } }, "parameters")).toEqual({ beta: { on: true, min: 1, max: 2, start: 1.5 } });
    expect(ticksOf(null, "initial")).toEqual({});
  });
  it("suggests bounds a factor of 10 each way", () => {
    expect(suggestBounds(0.4)).toEqual({ min: 0.04, max: 4, start: 0.4 });
    expect(suggestBounds(0).min).toBeGreaterThan(0);
  });
});

describe("what blocks a fit", () => {
  const preview = { spec_sha256: "s", data_sha256: "d" };
  const fit = { data: { series: [] }, spec: { series: [{ name: "c", noise: "poisson", reporting_fraction: { value: 1, fit: false } }] }, settings: { parameters: { beta: { min: 0.1, max: 2, start: 1 } } }, confirmed: { spec_sha256: "s", data_sha256: "d" } };
  const b = (over = {}) => blockers({ fit, preview, previewError: null, validationOk: true, ...over });
  it("is empty when everything is in place", () => expect(b()).toEqual([]));
  it("needs a valid model, data, a specification and something to fit", () => {
    expect(b({ validationOk: false })[0]).toMatch(/model needs attention/);
    expect(b({ fit: null }).join()).toMatch(/Read a data file/);
    expect(b({ fit: { ...fit, spec: { series: [] } } }).join()).toMatch(/Describe how each series/);
    expect(b({ fit: { ...fit, settings: {} } }).join()).toMatch(/Tick at least one/);
  });
  it("counts a fitted observation parameter as something to fit", () => {
    const f = { ...fit, settings: {}, spec: { series: [{ ...fit.spec.series[0], reporting_fraction: { value: 0.5, fit: true } }] } };
    expect(b({ fit: f })).toEqual([]);
  });
  it("shows the server's reason, and waits for the preview", () => {
    expect(b({ previewError: "Series 'c': say what a row's date means." })).toContain("Series 'c': say what a row's date means.");
    expect(b({ preview: null })[0]).toMatch(/Checking/);
  });
  it("needs the reading confirmed, and again whenever the reading changes", () => {
    expect(b({ fit: { ...fit, confirmed: null } }).join()).toMatch(/Confirm how your data/);
    expect(b({ preview: { spec_sha256: "other", data_sha256: "d" } }).join()).toMatch(/Confirm how your data/);
    expect(b({ preview: { spec_sha256: "s", data_sha256: "other" } }).join()).toMatch(/Confirm how your data/);
  });
});

describe("small things", () => {
  it("builds the job for the server", () => {
    const j = buildJob({ model: 1 }, { data: { a: 1 }, spec: { series: [] }, settings: { n_starts: 2 }, options: { profile: false }, record: { x: 1 }, confirmed: { y: 1 } });
    expect(j).toEqual({ schema: JOB_SCHEMA, model: { model: 1 }, data: { a: 1 }, spec: { series: [] }, settings: { n_starts: 2 }, options: { profile: false } });
  });
  it("marks a fit made for another model as stale", () => {
    expect(isStale({ hashes: { model: "a" } }, "b")).toBe(true);
    expect(isStale({ hashes: { model: "a" } }, "a")).toBe(false);
    expect(isStale(null, "a")).toBe(false); expect(isStale({ hashes: { model: "a" } }, null)).toBe(false);
  });
  it("writes the budget and progress in words", () => {
    expect(budgetText(1800)).toBe("30 minutes"); expect(budgetText(45)).toBe("45 seconds"); expect(budgetText(7200)).toBe("2 hours"); expect(budgetText(0)).toBe("");
    expect(progressText(null)).toMatch(/Waiting/);
    expect(progressText({ stage_label: "Intervals", fraction: 0.456, message: "beta" })).toBe("Intervals (46%): beta");
    expect(progressText({ stage: "fit", fraction: 1 })).toBe("fit (99%)");
  });
});

import { checkSummary, estimateRows, identSummary, intervalText, quantityName, r0Text, rateLines, stoppedStages } from "./fitting.js";
describe("showing a fit", () => {
  const iv = { lower: 0.39, upper: 0.41, lower_open: false, upper_open: false };
  it("writes an interval, and never writes a number for an open side", () => {
    expect(intervalText(iv, 0.95)).toBe("95 % interval 0.39 to 0.41");
    expect(intervalText({ lower: 1, upper: 5, lower_open: false, upper_open: true }, 0.95)).toMatch(/from 1; the upper side is not determined/);
    expect(intervalText({ lower: 1, upper: 5, lower_open: true, upper_open: false }, 0.95)).toMatch(/up to 5; the lower side is not determined/);
    expect(intervalText({ lower: 1, upper: 5, lower_open: true, upper_open: true }, 0.95)).toMatch(/not determined by these data on either side/);
    expect(intervalText({ lower: 1, upper: 5, lower_open: true, upper_open: true }, 0.95)).not.toMatch(/\d\.\d|\b5\b/);
    expect(intervalText(undefined, 0.95)).toBe("no interval was computed");
  });
  it("names quantities in words", () => {
    expect(quantityName("init:I")).toBe("I at time zero"); expect(quantityName("beta")).toBe("beta");
    expect(quantityName("cases:reporting_fraction")).toMatch(/cases . reporting fraction/);
  });
  it("makes one row per fitted quantity with its interval and flags", () => {
    const rec = { estimate: { beta: 0.3997, "init:I": 10.37 }, level: 0.95, intervals: { beta: iv, "init:I": { lower: 7, upper: 14, lower_open: false, upper_open: true } }, fit: { at_bound: ["init:I"] } };
    const rows = estimateRows(rec);
    expect(rows.map((r) => r.name)).toEqual(["beta", "I at time zero"]);
    expect(rows[0]).toMatchObject({ estimate: "0.3997", open: false, atBound: false });
    expect(rows[1]).toMatchObject({ open: true, atBound: true });
    expect(estimateRows(null)).toEqual([]);
  });
  it("adds R0 as a last row only when its profile interval was found", () => {
    const base = { estimate: { beta: 1 }, level: 0.95, intervals: { beta: iv } };
    const r0 = { available: true, complete: true, estimate: 3.85, lower: 3.57, upper: 4.16, lower_open: false, upper_open: false };
    const rows = estimateRows({ ...base, profile: { r0 } });
    expect(rows.map((r) => r.key)).toEqual(["beta", "R0"]);
    expect(rows[1]).toMatchObject({ estimate: "3.85", interval: "95 % interval 3.57 to 4.16", open: false });
    expect(estimateRows({ ...base, profile: { r0: { ...r0, upper_open: true } } })[1].open).toBe(true);
    expect(estimateRows({ ...base, profile: { r0: { available: false, reason: "x" } } }).length).toBe(1);
    expect(estimateRows({ ...base, profile: { r0: { available: true, complete: false } } }).length).toBe(1);
    expect(estimateRows(base).length).toBe(1);
  });
  it("writes each rate per day, with the model's own unit when it is not the day, and a mean time for a leaving rate", () => {
    const base = { key: "gamma", model_time_unit: "day", estimate: 0.4579, per_day: 0.4579, lower_per_day: 0.4293, upper_per_day: 0.4894, interval_open: false, has_interval: true, leaves: "I", mean_days: 2.184, mean_days_lower: 2.043, mean_days_upper: 2.329 };
    expect(rateLines({ level: 0.95, rates: [base] })[0]).toBe("gamma = 0.4579 per day, 95 % interval 0.4293 to 0.4894; mean time before leaving I by this route 2.184 days (2.043 to 2.329).");
    expect(rateLines({ level: 0.95, rates: [{ key: "beta", model_time_unit: "week", estimate: 7, per_day: 1, lower_per_day: null, upper_per_day: null, interval_open: true }] })[0])
      .toBe("beta = 1 per day (7 per week, the model's own unit), interval not determined by these data on at least one side.");
    expect(rateLines({})).toEqual([]);
  });
  it("states the R0 range as a range over sets, or nothing", () => {
    expect(r0Text({ region: { r0: { available: true, estimate: 2, lower: 1.9, upper: 2.1, n_sets: 11, level: 0.95 } } })).toMatch(/over 11 parameter sets inside the 95 % region it ranges from 1.9 to 2.1/);
    expect(r0Text({ region: { r0: { available: false } } })).toBeNull(); expect(r0Text({})).toBeNull();
  });
  it("summarises identifiability with the confounded combinations and the weakest direction", () => {
    const rec = { identifiability: { label: "CHECKED NUMERICALLY", verdict: "CONFOUNDED", statement: "Local check", status: "complete", estimate: { confounded_directions: [[{ key: "beta", loading: 0.7 }, { key: "init:I", loading: -0.7 }]], weakest_direction: { ratio: 0.06, direction: [{ key: "init:I", loading: -0.99 }] } } } };
    const s = identSummary(rec);
    expect(s.confounded[0]).toBe("beta (+0.70), I at time zero (\u22120.70)");
    expect(s.weakest.combo).toBe("I at time zero (\u22120.99)"); expect(s.stopped).toBeNull();
    expect(identSummary({})).toBeNull();
    expect(identSummary({ identifiability: { ...rec.identifiability, status: "stopped: cancelled" } }).stopped).toBe("stopped: cancelled");
  });
  it("lists stages that did not finish, and failed checks", () => {
    expect(stoppedStages({ fit: { status: "complete" }, profile: { status: "stopped: time budget" }, region: { status: "complete" } })).toEqual(["the interval calculation (stopped: time budget)"]);
    expect(stoppedStages(null)).toEqual([]);
    const c = checkSummary({ checks: [{ status: "pass" }, { status: "FAIL", name: "x" }] });
    expect(c).toMatchObject({ total: 2, passed: 1 }); expect(c.failed[0].name).toBe("x");
  });
});

describe("a count that is a sum of compartments", () => {
  const comps = ["S", "E", "I", "R", "D"];
  it("reads the parts of a compartment, of a sum, and of a flow quantity", () => {
    expect(stockParts("I")).toEqual(["I"]);
    expect(stockParts("I+R+D")).toEqual(["I", "R", "D"]);
    expect(stockParts("new_infections")).toEqual([]);
    expect(stockParts("cumulative_new_infections")).toEqual([]);
  });
  it("adds a compartment in the model's order and takes one away", () => {
    expect(toggleCompartment("D", "I", comps)).toBe("I+D");
    expect(toggleCompartment("I+D", "R", comps)).toBe("I+R+D");
    expect(toggleCompartment("I+R+D", "R", comps)).toBe("I+D");
  });
  it("never leaves a sum empty", () => {
    expect(toggleCompartment("I", "I", comps)).toBe("I");
  });
});

describe("origin", () => {
  const base = { series: [{ name: "a" }] };
  it("is off by default and can be switched off again", () => {
    expect(base.origin).toBeUndefined();
    const on = withOrigin(base, {});
    expect(on.origin).toEqual({ value: 0, fit: false });
    expect(withOrigin(on, null).origin).toBeUndefined();
  });
  it("a fixed origin carries only its value", () => {
    expect(withOrigin(base, { value: 3 }).origin).toEqual({ value: 3, fit: false });
  });
  it("a fitted origin carries min, max and start, inside the bounds", () => {
    const o = withOrigin(withOrigin(base, { value: 3 }), { fit: true }).origin;
    expect(o).toEqual({ value: 3, fit: true, min: 0, max: 10, start: 3 });
    const wide = withOrigin(base, { value: 20, fit: true }).origin;
    expect(wide.max).toBe(40);
    expect(wide.start).toBe(20);
  });
  it("switching fit off drops the bounds", () => {
    const o = withOrigin(withOrigin(base, { value: 2, fit: true }), { fit: false }).origin;
    expect(o).toEqual({ value: 2, fit: false });
  });
  it("is kept when the data are read again", () => {
    const sp = withOrigin(base, { value: 4 });
    expect(defaultSpec({ series: [{ name: "a" }] }, sp).origin).toEqual({ value: 4, fit: false });
  });
});
