import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import FitResults from "./FitResults.jsx";

const record = {
  label: "ESTIMATED", statement: "ESTIMATED: values chosen to make the model match these data.", label_reasons: [], n_observations: 12, loglik: -74.5, level: 0.95,
  estimate: { beta: 0.3997, "init:I": 10.37 },
  intervals: { beta: { lower: 0.39, upper: 0.41, lower_open: false, upper_open: false }, "init:I": { lower: 7, upper: 14, lower_open: false, upper_open: true } },
  fit: { status: "complete" }, profile: { status: "complete" }, region: { status: "stopped: cancelled", r0: { available: false } },
  identifiability: { label: "CHECKED NUMERICALLY", verdict: "CONFOUNDED", statement: "Local and generic check.", status: "complete", estimate: { confounded_directions: [[{ key: "beta", loading: 0.7 }, { key: "init:I", loading: -0.7 }]], weakest_direction: { ratio: 0.01, direction: [{ key: "init:I", loading: -1 }] } } },
  limitations: ["The intervals are approximate."], checks: [{ status: "pass", name: "A" }, { status: "FAIL", name: "B", detail: "d" }], hashes: { model: "m1" },
};
const live = { phase: "done", id: "job1", job: { files: ["report.html", "fit_record.json", "reproducibility_bundle.zip", "fit.png"] } };

describe("fit results", () => {
  it("shows estimates with intervals, and an open side in words", () => {
    render(<FitResults record={record} stale={false} run={{ phase: "idle" }} />);
    expect(screen.getByText("95 % interval 0.39 to 0.41")).toBeTruthy();
    expect(screen.getByText(/from 7; the upper side is not determined/)).toBeTruthy();
    expect(screen.getByText(/1 of 2 fit cross-checks passed/)).toBeTruthy();
  });
  it("says which stage did not finish", () => {
    render(<FitResults record={record} stale={false} run={{ phase: "idle" }} />);
    expect(screen.getByText(/Did not finish: the sampling of the likelihood region \(stopped: cancelled\)/)).toBeTruthy();
  });
  it("withholds the numbers of a fit made for another model", () => {
    render(<FitResults record={record} stale run={{ phase: "idle" }} />);
    expect(screen.getByText(/belongs to an earlier version of the model/)).toBeTruthy();
    expect(screen.queryByText("95 % interval 0.39 to 0.41")).toBeNull();
  });
  it("shows reasons, not the ESTIMATED definition, for a NOT DECIDED fit", () => {
    render(<FitResults record={{ ...record, label: "NOT DECIDED", label_reasons: ["check failed: gradient"] }} stale={false} run={{ phase: "idle" }} />);
    expect(screen.getByText(/Do not rely on these values. check failed: gradient/)).toBeTruthy();
    expect(screen.queryByText(/values chosen to make the model match/)).toBeNull();
  });
  it("shows the confounded combinations on the Identifiability tab", () => {
    render(<FitResults record={record} stale={false} run={{ phase: "idle" }} />);
    fireEvent.click(screen.getByRole("tab", { name: "Identifiability" }));
    expect(screen.getByText("beta (+0.70), I at time zero (\u22120.70)")).toBeTruthy();
    expect(screen.getByText(/does not mean narrow intervals/)).toBeTruthy();
  });
  it("offers the report and downloads only while the server holds the fit", () => {
    const { rerender } = render(<FitResults record={record} stale={false} run={{ phase: "idle" }} />);
    expect(screen.queryByRole("tab", { name: "Full report" })).toBeNull();
    expect(screen.getByText(/kept by the server for a limited time/)).toBeTruthy();
    rerender(<FitResults record={record} stale={false} run={live} />);
    expect(screen.getByRole("tab", { name: "Full report" })).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Files" }));
    expect(screen.getByText("Download the bundle").getAttribute("href")).toBe("/api/fits/job1/files/reproducibility_bundle.zip");
  });
  it("renders nothing without a record", () => {
    const { container } = render(<FitResults record={null} stale={false} run={{ phase: "idle" }} />);
    expect(container.innerHTML).toBe("");
  });
  it("offers to rebuild the figure, report and downloads from the saved fit, and not for an outdated fit", () => {
    const onRebuild = vi.fn();
    const { unmount } = render(<FitResults record={record} stale={false} run={{ phase: "idle" }} onRebuild={onRebuild} />);
    fireEvent.click(screen.getByText(/Rebuild them from this saved fit/));
    expect(onRebuild).toHaveBeenCalledTimes(1);
    unmount();
    render(<FitResults record={record} stale={true} run={{ phase: "idle" }} onRebuild={onRebuild} />);
    expect(screen.queryByText(/Rebuild them from this saved fit/)).toBeNull();
    expect(screen.getByText(/belongs to an earlier version of the model/)).toBeTruthy();
  });
  it("shows why a rebuild was refused", () => {
    render(<FitResults record={record} stale={false} run={{ phase: "failed", error: "The saved fit does not match this model" }} onRebuild={() => {}} />);
    expect(screen.getByText(/The saved fit does not match this model/)).toBeTruthy();
  });
});
