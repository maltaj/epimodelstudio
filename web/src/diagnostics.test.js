import { describe, expect, it } from "vitest";
import { diagnosticsText } from "./diagnostics.js";

const base = {
  model: { name: "SIR", compartments: ["S", "I", "R"], flows: [{ src: "S", dst: "I", rate: "beta*S*I", infection: true }], parameters: { beta: 0.5 } },
  validation: { status: "ok", error: null, warnings: [] }, run: { phase: "idle", error: null, id: null },
  projectCount: 2, env: { href: "http://127.0.0.1:8000/", userAgent: "TestBrowser/1", width: 1400, height: 820 }, now: new Date("2026-11-19T12:00:00Z"),
};

describe("diagnostics text", () => {
  it("states the engine, the page, the model and its checks", () => {
    const t = diagnosticsText({ ...base, health: { engine_version: "0.10.0", schema: "epimodel-model/2" } });
    expect(t).toContain("Time: 2026-11-19T12:00:00.000Z");
    expect(t).toContain("Engine: 0.10.0 (schema epimodel-model/2)");
    expect(t).toContain("Model: SIR; 3 compartments, 1 flows");
    expect(t).toContain("Check of the model: ok");
    expect(t).toContain("Saved projects in this browser: 2");
    expect(t).toContain('"rate": "beta*S*I"');                       // the model itself is included
  });
  it("says so when the server cannot be reached and reports errors and warnings", () => {
    const t = diagnosticsText({ ...base, health: null, healthError: "Cannot reach the server.", validation: { status: "error", error: "No infected compartments", warnings: ["w"] }, run: { phase: "failed", error: "boom", id: "j1" } });
    expect(t).toContain("Engine: not reachable (Cannot reach the server.)");
    expect(t).toContain("Check of the model: error (No infected compartments); 1 warning(s)");
    expect(t).toContain("Analysis: failed (boom); job j1");
  });
});
