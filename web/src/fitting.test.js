import { describe, it, expect } from "vitest";
import { blockers, budgetText, buildJob, buildSettings, defaultMapping, defaultSpec, isStale, JOB_SCHEMA, mappingProblems, progressText, suggestBounds, ticksOf, timeIsNumeric, withNoise } from "./fitting.js";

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
