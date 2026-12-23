import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { useState } from "react";
import DataTab from "./DataTab.jsx";

const model = { compartments: ["S", "I", "R"] };
const data = { time: ["2020-03-02", "2020-03-09"], series: [{ name: "cases", quantity: "new_infections", values: [5, 9] }] };
const spec = { series: [{ name: "cases", noise: "negbin", reporting_fraction: { value: 1, fit: false }, dispersion: { value: 0.1, fit: false } }] };
const preview = { reading: [{ name: "cases", text: "cases: row 2020-03-02 = new infections in the 7 days starting on that date." }], notes: [], n_observations: 2, spec_sha256: "s1", data_sha256: "d1",
  model_hash: "m1", time_origin: "2020-03-02", candidates: { parameters: [], initial: [{ key: "init:I", compartment: "I", value: 10 }], time_unit: "day" }, budget: { default_s: 1800, min_s: 60, max_s: 7200 } };

function Host({ initial, pv = preview, previewError = null, validationOk = true, runner }) {
  const [fit, setFit] = useState(initial);
  return <><DataTab model={model} fit={fit} setFit={setFit} preview={pv} previewState={{ preview: pv, error: previewError, checking: false }} validationOk={validationOk} runner={runner} onOpenSetup={() => {}} /><div data-testid="fit" data-json={JSON.stringify(fit)} /></>;
}
const runner = (over = {}) => ({ run: { phase: "idle", id: null, job: null, error: null, record: null }, cancel: vi.fn(), begin: vi.fn(), ...over });
const state = () => JSON.parse(screen.getByTestId("fit").getAttribute("data-json"));

describe("the Data tab", () => {
  it("says truthfully that the file goes to the server and what is kept", () => {
    render(<Host initial={null} pv={null} runner={runner()} />);
    expect(screen.getByText(/sent to the server to be read, and the server keeps nothing of it/)).toBeTruthy();
    expect(screen.queryByText(/never leave your computer/)).toBeNull();
  });
  it("asks what a row's date means, with no default, and keeps the choice in the specification", () => {
    render(<Host initial={{ data, spec }} runner={runner()} />);
    const first = screen.getByRole("button", { name: "The first day of the period" });
    expect(first.className).not.toMatch(/on/);
    fireEvent.click(first);
    expect(state().spec.series[0].anchor).toBe("start");
    fireEvent.click(screen.getByRole("button", { name: "The last day of the period" }));
    expect(state().spec.series[0].anchor).toBe("end");
  });
  it("cannot start until the reading is confirmed, a parameter is ticked and the model is valid", () => {
    const r = runner();
    render(<Host initial={{ data, spec, settings: { parameters: { beta: { min: 0.1, max: 2, start: 1 } } } }} runner={r} />);
    const go = screen.getByRole("button", { name: "Fit the model to the data" });
    expect(go.disabled).toBe(true);
    expect(screen.getByText("Confirm how your data will be read.")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("This is how my data should be read."));
    expect(go.disabled).toBe(false);
    fireEvent.click(go);
    expect(r.begin).toHaveBeenCalledTimes(1);
  });
  it("withdraws the confirmation when the specification changes", () => {
    render(<Host initial={{ data, spec: { series: [{ ...spec.series[0], anchor: "start" }] }, confirmed: { spec_sha256: "s1", data_sha256: "d1" } }} runner={runner()} />);
    expect(screen.getByLabelText("This is how my data should be read.").checked).toBe(true);
    fireEvent.change(screen.getByLabelText("Noise of cases"), { target: { value: "poisson" } });
    expect(state().confirmed).toBeNull();
    expect(state().spec.series[0].dispersion).toBeUndefined();
  });
  it("shows the server's reason instead of the reading when the preview is refused", () => {
    render(<Host initial={{ data, spec }} pv={null} previewError="Series 'cases': say what a row's date means." runner={runner()} />);
    expect(screen.getAllByText("Series 'cases': say what a row's date means.").length).toBeGreaterThan(0);
    expect(screen.queryByLabelText("This is how my data should be read.")).toBeNull();
  });
  it("shows a NOT DECIDED fit with its reasons and without the ESTIMATED definition", () => {
    const record = { label: "NOT DECIDED", label_reasons: ["check failed: gradient"], statement: "ESTIMATED: values chosen to make the model match", sentences: ["beta is ESTIMATED at 0.3"], hashes: { model: "m1" } };
    render(<Host initial={{ data, spec, record }} runner={runner()} />);
    expect(screen.getByText(/Do not rely on these values/).textContent).toMatch(/check failed: gradient/);
    expect(screen.queryByText(/values chosen to make the model match/)).toBeNull();
  });
  it("marks a fit made for another model and withholds its numbers", () => {
    const record = { label: "ESTIMATED", statement: "ESTIMATED: ...", sentences: ["beta is ESTIMATED at 0.3"], hashes: { model: "OLD" } };
    render(<Host initial={{ data, spec, record }} runner={runner()} />);
    expect(screen.getByText(/earlier version of this model/)).toBeTruthy();
    expect(screen.queryByText("beta is ESTIMATED at 0.3")).toBeNull();
  });
  it("shows progress and a cancel button while a fit runs, and locks the choices", () => {
    const r = runner({ run: { phase: "running", id: "x", job: { progress: { stage_label: "Intervals", fraction: 0.5, message: "beta" } }, error: null, record: null } });
    render(<Host initial={{ data, spec }} runner={r} />);
    expect(screen.getByText(/Intervals \(50%\): beta/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(r.cancel).toHaveBeenCalled();
    expect(screen.getByLabelText("This is how my data should be read.").disabled).toBe(true);
  });
  it("ticking an initial value offers bounds a factor of 10 each way and unticking removes it", () => {
    render(<Host initial={{ data, spec }} runner={runner()} />);
    fireEvent.click(screen.getByLabelText(/I at time zero/));
    expect(state().settings.initial.I).toEqual({ min: 1, max: 100, start: 10 });
    fireEvent.click(screen.getByLabelText(/I at time zero/));
    expect(state().settings.initial.I).toBeUndefined();
  });
});
