import { describe, it, expect } from "vitest";
import * as O from "./ops.js";
import { reducer, initialState, MAX_HISTORY } from "./reducer.js";

const sir = () => O.emptyModel();

describe("names", () => {
  it("accepts identifiers and rejects reserved and malformed names", () => {
    for (const ok of ["S", "I2", "Lambda_S", "_x"]) expect(O.validName(ok)).toBe(true);
    for (const bad of ["", "2S", "S I", "N", "pi", "exp", "a-b", "N_T1", "S\n", null, 5]) expect(O.validName(bad)).toBe(false);
  });
  it("finds parameter names in rates but not numbers, functions or constants", () => {
    expect(O.namesIn("beta*S*I/N")).toEqual(["beta", "S", "I"]);
    expect(O.namesIn("1e-3*exp(-k*t0) + max(a, 2.5) + pi*S")).toEqual(["k", "t0", "a", "S"]);
    expect(O.namesIn("")).toEqual([]);
  });
  it("makes unique names", () => {
    expect(O.uniqueName("X", ["X", "X1"])).toBe("X2");
    expect(O.uniqueName("Y", ["X"])).toBe("Y");
  });
});

describe("compartments", () => {
  it("adds with a fresh name and zero initial value, without mutating the input", () => {
    const m = sir(), before = JSON.stringify(m);
    const r = O.addCompartment(m);
    expect(r.name).toBe("X"); expect(r.model.compartments).toEqual(["S", "I", "R", "X"]); expect(r.model.init.X).toBe(0);
    expect(JSON.stringify(m)).toBe(before);
    expect(O.addCompartment(r.model).name).toBe("X1");
  });
  it("removes a compartment together with its flows, initial value and infected flag", () => {
    const m = O.removeCompartment(sir(), "I");
    expect(m.compartments).toEqual(["S", "R"]); expect(m.flows).toEqual([]); expect(m.infected).toEqual([]); expect("I" in m.init).toBe(false);
  });
  it("renames everywhere, only whole words in rates", () => {
    let m = sir(); m.parameters.Sx = 1; m.flows[0].rate = "beta*S*I + Sx*S";
    const r = O.renameCompartment(m, "S", "Susc");
    expect(r.error).toBeNull();
    expect(r.model.compartments[0]).toBe("Susc"); expect(r.model.flows[0].src).toBe("Susc");
    expect(r.model.flows[0].rate).toBe("beta*Susc*I + Sx*Susc"); expect(r.model.init.Susc).toBe(0.99); expect("S" in r.model.init).toBe(false);
  });
  it("refuses a duplicate or invalid new name and leaves the model alone", () => {
    const m = sir();
    expect(O.renameCompartment(m, "S", "I").error).toMatch(/already used/);
    expect(O.renameCompartment(m, "S", "beta").error).toMatch(/already used/);
    expect(O.renameCompartment(m, "S", "2x").error).toMatch(/not a valid name/);
    expect(O.renameCompartment(m, "S", "N").model).toBe(m);
  });
  it("keeps positions through rename, add and remove", () => {
    let m = { ...sir(), positions: { S: [0, 0], I: [2, 0], R: [4, 0] } };
    m = O.renameCompartment(m, "I", "Inf").model;
    expect(m.positions.Inf).toEqual([2, 0]); expect("I" in m.positions).toBe(false);
    m = O.addCompartment(m, [1, 1]).model; expect(m.positions.X).toEqual([1, 1]);
    m = O.removeCompartment(m, "Inf"); expect("Inf" in m.positions).toBe(false);
  });
  it("sets infected in compartment order", () => {
    let m = O.setInfected(sir(), "S", true); expect(m.infected).toEqual(["S", "I"]);
    m = O.setInfected(m, "I", false); expect(m.infected).toEqual(["S"]);
  });
});

describe("flows", () => {
  it("adds a transition with a new parameter so the flow is valid at once", () => {
    const r = O.addFlow(sir(), "S", "R");
    expect(r.error).toBeNull(); expect(r.model.flows.at(-1)).toEqual({ src: "S", dst: "R", rate: "r_S_R*S", infection: false });
    expect(r.model.parameters.r_S_R).toBe(0.1); expect(O.missingParameters(r.model)).toEqual([]);
  });
  it("adds inflow and outflow with outside as null", () => {
    let r = O.addFlow(sir(), null, "S"); expect(r.model.flows.at(-1)).toEqual({ src: null, dst: "S", rate: "Lambda_S", infection: false });
    r = O.addFlow(r.model, "I", null); expect(r.model.flows.at(-1).rate).toBe("mu_I*I"); expect(O.missingParameters(r.model)).toEqual([]);
  });
  it("adds a flow out of or into a compartment created on the spot", () => {
    const out = O.addFlowWithNew(sir(), "I", "out");
    expect(out.error).toBeNull(); expect(out.model.compartments).toContain(out.name);
    expect(out.model.flows.at(-1)).toMatchObject({ src: "I", dst: out.name, infection: false });
    expect(out.index).toBe(out.model.flows.length - 1); expect(O.missingParameters(out.model)).toEqual([]);
    const inn = O.addFlowWithNew(sir(), "S", "in");
    expect(inn.model.flows.at(-1)).toMatchObject({ src: inn.name, dst: "S" });
    expect(inn.model.init[inn.name]).toBe(0);
  });
  it("refuses self-loops and outside-to-outside", () => {
    expect(O.addFlow(sir(), "S", "S").error).toMatch(/itself/);
    expect(O.addFlow(sir(), null, null).error).toMatch(/at least one end/);
  });
  it("two flows between the same pair get different parameter names", () => {
    let m = O.addFlow(sir(), "S", "R").model; m = O.addFlow(m, "S", "R").model;
    expect(Object.keys(m.parameters).filter((k) => k.startsWith("r_S_R"))).toEqual(["r_S_R", "r_S_R1"]);
  });
  it("updates and removes by index", () => {
    let m = O.updateFlow(sir(), 1, { rate: "2*gamma*I", label: "recovery" });
    expect(m.flows[1]).toMatchObject({ rate: "2*gamma*I", label: "recovery" });
    m = O.updateFlow(m, 1, { label: "" }); expect("label" in m.flows[1]).toBe(false);
    expect(O.removeFlow(m, 0).flows).toHaveLength(1);
  });
});

describe("parameters", () => {
  it("finds missing and unused parameters and can add the missing ones", () => {
    const m = O.updateFlow(sir(), 0, { rate: "beta*S*I/N + kappa*S" });
    expect(O.missingParameters(m)).toEqual(["kappa"]);
    expect(O.addMissingParameters(m).parameters.kappa).toBe(0.1);
    expect(O.unusedParameters(O.removeFlow(sir(), 1))).toEqual(["gamma"]);
  });
  it("round-trips a parameter entry: bare number when nothing else is set", () => {
    expect(O.paramEntry(O.paramView(0.5))).toBe(0.5);
    const e = { duration: 5, duration_unit: "day", label: "Latent period" };
    expect(O.paramEntry(O.paramView(e))).toEqual(e);
    const f = { value: 0.6, unit: "1/day", label: "x", min: 0.1, max: 2, source: "s" };
    expect(O.paramEntry(O.paramView(f))).toEqual(f);
    expect(O.paramEntry({ ...O.paramView(0.5), unit: "1/day" })).toEqual({ value: 0.5, unit: "1/day" });
  });
  it("switching between value and duration drops the other field", () => {
    const v = { ...O.paramView({ value: 0.2, unit: "1/day" }), mode: "duration", duration: 5, durationUnit: "day" };
    expect(O.paramEntry(v)).toEqual({ duration: 5, duration_unit: "day" });
  });
  it("renames a parameter in every rate, whole words only, and refuses clashes", () => {
    let m = sir(); m.parameters.beta2 = 1;
    const r = O.renameParameter(m, "beta", "transmission");
    expect(r.model.flows[0].rate).toBe("transmission*S*I"); expect("beta" in r.model.parameters).toBe(false);
    expect(O.renameParameter(m, "beta", "S").error).toMatch(/already used/);
    expect(O.renameParameter(m, "beta", "beta2").error).toMatch(/already used/);
  });
});

describe("canvas view", () => {
  it("builds one node per compartment and one edge per flow, with one outside marker per outside flow", () => {
    let m = O.addFlow(O.addFlow(sir(), null, "S").model, "I", null).model;
    const g = O.toGraph(m);
    expect(g.nodes.filter((n) => n.type === "compartment")).toHaveLength(3); expect(g.nodes.filter((n) => n.type === "outside")).toHaveLength(2);
    expect(g.edges).toHaveLength(4);
    const inflow = g.edges.find((e) => e.data.index === 2); expect(inflow.source).toBe(O.OUTSIDE + "2"); expect(inflow.target).toBe("S");
    expect(g.edges.find((e) => e.data.index === 3).target).toBe(O.OUTSIDE + "3");
    expect(g.nodes.find((n) => n.id === "I").data.infected).toBe(true);
    expect(O.isOutside(O.OUTSIDE + "2")).toBe(true); expect(O.isOutside("S")).toBe(false);
  });
  it("puts inflow markers above their compartment and outflow markers below, side by side when there are several", () => {
    let m = O.addFlow(sir(), null, "S").model; m = O.addFlow(m, "S", null).model; m = O.addFlow(m, "S", null).model; m = O.addFlow(m, "S", null).model;
    const g = O.toGraph(m); const S = g.nodes.find((n) => n.id === "S").position;
    const marks = g.nodes.filter((n) => n.type === "outside");
    expect(marks[0].position.y).toBeLessThan(S.y);
    const below = marks.slice(1); expect(below.every((n) => n.position.y > S.y)).toBe(true);
    expect(new Set(below.map((n) => n.position.x)).size).toBe(3);
  });
  it("no outside node when no flow leaves or enters the system", () => {
    expect(O.toGraph(sir()).nodes.some((n) => n.type === "outside")).toBe(false);
  });
  it("converts positions between canvas pixels and diagram units (y flips) without drift", () => {
    expect(O.toPx([1.5, 1])).toEqual({ x: 120, y: -80 });
    expect(O.fromPx(O.toPx([1.5, 1]))).toEqual([1.5, 1]);
    expect(O.fromPx({ x: 0, y: 0 })).toEqual([0, 0]); expect(Object.is(O.fromPx({ x: 0, y: 0 })[1], -0)).toBe(false);
  });
  it("stores node positions without touching the outside node", () => {
    const g = O.toGraph(O.addFlow(sir(), null, "S").model);
    const moved = g.nodes.map((n) => (n.id === "S" ? { ...n, position: { x: 80, y: -160 } } : O.isOutside(n.id) ? { ...n, position: { x: 5, y: 5 } } : n));
    const m = O.setPositions(O.addFlow(sir(), null, "S").model, moved);
    expect(m.positions.S).toEqual([1, 2]); expect(Object.keys(m.positions).some(O.isOutside)).toBe(false); expect(m.positions.I).toEqual([2.5, 0]);
  });
  it("parallel flows between the same pair get different curvature slots", () => {
    const m = O.addFlow(sir(), "S", "I").model;
    expect(O.toGraph(m).edges.filter((e) => e.source === "S" && e.target === "I").map((e) => [e.data.parallel, e.data.count])).toEqual([[0, 2], [1, 2]]);
  });
});

describe("files", () => {
  it("builds the document sent to the server, without a hash", () => {
    const d = O.toDoc(sir()); expect(d.schema).toBe("epimodel-model/2"); expect(d.hash).toBeUndefined(); expect(d.model.name).toBe("New model");
  });
  it("accepts a model file, a bare model, and refuses other JSON", () => {
    const m = sir();
    expect(O.modelFromAny({ schema: "x", hash: "h", model: m }).name).toBe("New model");
    expect(O.modelFromAny(m).compartments).toHaveLength(3);
    expect(O.modelFromAny({ ...m, flows: [{ src: null, dst: "S", rate: 3 }] }).flows[0]).toEqual({ src: null, dst: "S", rate: "3", infection: false });
    for (const bad of [null, 5, "x", [], {}, { model: {} }, { compartments: [], flows: [] }]) expect(() => O.modelFromAny(bad)).toThrow(/does not look like a model file/);
  });
  it("never shares state with its input", () => {
    const a = sir(), b = O.modelFromAny(a); b.name = "changed"; expect(a.name).toBe("New model");
  });
});

describe("editor state", () => {
  const r = (s, a) => reducer(s, a);
  it("undo and redo walk through the edits", () => {
    let s = initialState();
    s = r(s, { type: "setName", name: "A" }); s = r(s, { type: "setName", name: "B" });
    s = r(s, { type: "undo" }); expect(s.model.name).toBe("A");
    s = r(s, { type: "undo" }); expect(s.model.name).toBe("New model");
    s = r(s, { type: "undo" }); expect(s.model.name).toBe("New model");
    s = r(s, { type: "redo" }); s = r(s, { type: "redo" }); expect(s.model.name).toBe("B");
    s = r(s, { type: "setName", name: "C" }); expect(s.future).toEqual([]);
  });
  it("an edit that changes nothing adds no history", () => {
    let s = initialState(); s = r(s, { type: "renameCompartment", from: "S", to: "S" });
    expect(s.past).toHaveLength(0);
  });
  it("a refused rename keeps the model and shows the reason", () => {
    let s = initialState(); const before = s.model;
    s = r(s, { type: "renameCompartment", from: "S", to: "I" });
    expect(s.model).toBe(before); expect(s.notice.kind).toBe("error"); expect(s.past).toHaveLength(0);
    expect(r(s, { type: "dismissNotice" }).notice).toBeNull();
  });
  it("load starts a clean history", () => {
    let s = r(initialState(), { type: "setName", name: "A" }); s = r(s, { type: "load", model: O.emptyModel(), notice: { kind: "info", text: "hi" } });
    expect(s.past).toHaveLength(0); expect(s.dirty).toBe(false); expect(s.notice.text).toBe("hi");
  });
  it("history is capped", () => {
    let s = initialState(); for (let i = 0; i < MAX_HISTORY + 20; i++) s = r(s, { type: "setName", name: `n${i}` });
    expect(s.past).toHaveLength(MAX_HISTORY);
  });
  it("optional fields are removed when cleared", () => {
    let s = r(initialState(), { type: "setField", field: "time_unit", value: "day" }); expect(s.model.time_unit).toBe("day");
    s = r(s, { type: "setField", field: "time_unit", value: "unspecified" }); expect("time_unit" in s.model).toBe(false);
  });
  it("one undo step per drag, and no step when nothing moved", () => {
    let s = initialState(); const g = O.toGraph(s.model);
    s = r(s, { type: "movePositions", nodes: g.nodes.map((n) => ({ ...n, position: { x: n.position.x + 40, y: n.position.y } })) });
    expect(s.past).toHaveLength(1);
    const again = r(s, { type: "movePositions", nodes: O.toGraph(s.model).nodes }); expect(again).toBe(s);
  });
  it("deleting a compartment can be undone completely", () => {
    let s = initialState(); const before = JSON.stringify(s.model);
    s = r(s, { type: "removeCompartment", name: "I" }); s = r(s, { type: "undo" });
    expect(JSON.stringify(s.model)).toBe(before);
  });

  it("lays chains of linked compartments out as separate rows, with reservoirs in the main row", () => {
    const m = { compartments: ["Sh", "Ih", "Sv", "Iv"], flows: [
      { src: "Sh", dst: "Ih", rate: "a" }, { src: "Sv", dst: "Iv", rate: "b" }, { src: "Ih", dst: null, rate: "c" }] };
    const p = O.autoPositions(m);
    expect(p.Sh).toEqual([0, 0]); expect(p.Ih).toEqual([2.5, 0]); expect(p.Sv[0]).toBe(0); expect(p.Iv[0]).toBe(2.5);
    expect(p.Sv[1]).toBeLessThan(-5); expect(p.Iv[1]).toBe(p.Sv[1]);
    const c = { compartments: ["S", "I", "B"], flows: [{ src: "S", dst: "I", rate: "a" }, { src: null, dst: "B", rate: "x*I" }] };
    expect(O.autoPositions(c)).toEqual({ S: [0, 0], I: [2.5, 0], B: [5, 0] });
    const closed = { compartments: ["A", "B", "C", "D"], flows: [{ src: "A", dst: "B", rate: "r" }, { src: "C", dst: "D", rate: "r" }] };
    expect(O.autoPositions(closed).C[1]).toBe(-2.6);
  });
});

describe("showing a message", () => {
  it("keeps the model, the undo history and the unsaved flag", () => {
    let s = initialState(O.emptyModel());
    s = reducer(s, { type: "setName", name: "Edited" });
    expect(s.dirty).toBe(true); expect(s.past.length).toBe(1);
    const after = reducer(s, { type: "notify", notice: { kind: "error", text: "That file is not valid JSON." } });
    expect(after.notice.text).toBe("That file is not valid JSON.");
    expect(after.model).toBe(s.model); expect(after.past).toBe(s.past); expect(after.dirty).toBe(true); expect(after.loads).toBe(s.loads);
    expect(reducer(after, { type: "undo" }).model.name).not.toBe("Edited");          // undo still works after the message
  });
});
