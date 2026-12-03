import { describe, it, expect, beforeEach } from "vitest";
import { renameProject, diagramFileName, deleteProject, FILE_FORMAT, fileNameFor, hasProject, listProjects, loadProject, MAX_PROJECTS, projectFile, readProjectFile, saveProject } from "./projects.js";
import { emptyModel, toDoc } from "./model/ops.js";

beforeEach(() => localStorage.clear());
const doc = (name = "SIR") => toDoc({ ...emptyModel(), name });

describe("saved projects", () => {
  it("saves, lists newest first, loads and deletes", () => {
    const a = saveProject({ name: "First", doc: doc("First"), layout: null });
    const b = saveProject({ name: "Second", doc: doc("Second"), layout: null });
    expect(listProjects().map((p) => p.name)).toEqual(["Second", "First"]);
    expect(loadProject(a).doc.model.name).toBe("First");
    deleteProject(a);
    expect(hasProject(a)).toBe(false); expect(hasProject(b)).toBe(true);
    expect(loadProject(a)).toBeNull();
  });
  it("saving with an existing id replaces that project instead of adding one", () => {
    const id = saveProject({ name: "A", doc: doc("A"), layout: null });
    saveProject({ id, name: "A2", doc: doc("A2"), layout: null });
    expect(listProjects()).toHaveLength(1); expect(listProjects()[0].name).toBe("A2");
  });
  it("keeps the layout and drops anything that is not a pair of numbers", () => {
    const id = saveProject({ name: "L", doc: doc(), layout: { labels: { 0: [3, -4], 1: ["x", 2], 2: [1] }, markers: { __out__0: { x: 5, y: 6 }, bad: { x: "a", y: 1 } } } });
    expect(loadProject(id).layout).toEqual({ labels: { 0: [3, -4] }, markers: { __out__0: { x: 5, y: 6 } } });
  });
  it("refuses a model that is too large and a 51st project, with readable messages", () => {
    expect(() => saveProject({ name: "Big", doc: { model: { x: "a".repeat(260000) } }, layout: null })).toThrow(/too large/);
    for (let i = 0; i < MAX_PROJECTS; i++) saveProject({ name: "P" + i, doc: doc(), layout: null });
    expect(() => saveProject({ name: "One more", doc: doc(), layout: null })).toThrow(/up to 50/);
  });
  it("survives damaged storage", () => {
    localStorage.setItem("epimodel.projects.v1", "{not json");
    expect(listProjects()).toEqual([]);
    localStorage.setItem("epimodel.projects.v1", JSON.stringify({ version: 1, items: null }));
    expect(listProjects()).toEqual([]);
  });
  it("names are stored as text and cut to 200 characters", () => {
    const id = saveProject({ name: "<img src=x onerror=alert(1)>" + "z".repeat(300), doc: doc(), layout: null });
    expect(loadProject(id).name.length).toBe(200);
  });
});

describe("project files", () => {
  it("round-trips the model and layout through a file", () => {
    const layout = { labels: { 0: [3, -4], 1: ["x", 2] }, markers: { __out__0: { x: 5, y: 6 } } };
    const f = JSON.parse(JSON.stringify(projectFile({ name: "My SIR", doc: doc("My SIR"), layout })));
    expect(f.format).toBe(FILE_FORMAT);
    const back = readProjectFile(f);
    expect(back.name).toBe("My SIR");
    expect(back.doc.model.name).toBe("My SIR");
    expect(back.layout).toEqual({ labels: { 0: [3, -4] }, markers: { __out__0: { x: 5, y: 6 } } });
  });
  it("treats a plain model file as not a project file", () => {
    expect(readProjectFile(doc())).toBeNull();
    expect(readProjectFile(null)).toBeNull();
  });
  it("refuses a newer version and an empty project file with readable messages", () => {
    expect(() => readProjectFile({ format: FILE_FORMAT, version: 2, doc: doc() })).toThrow(/newer version/);
    expect(() => readProjectFile({ format: FILE_FORMAT, version: 1 })).toThrow(/no model/);
  });
  it("makes a safe file name", () => {
    expect(fileNameFor("SIR: a/b?")).toBe("SIR_a_b_.json");
    expect(fileNameFor("")).toBe("model.json");
  });
});

describe("rename", () => {
  it("changes the name (and the model name) and keeps the saved time", () => {
    const id = saveProject({ name: "Old", doc: doc("Old") });
    const t = loadProject(id).saved_at;
    renameProject(id, "  New name  ");
    const p = loadProject(id);
    expect(p.name).toBe("New name"); expect(p.doc.model.name).toBe("New name"); expect(p.saved_at).toBe(t);
  });
  it("refuses an empty name or an unknown project with a readable message", () => {
    const id = saveProject({ name: "A", doc: doc("A") });
    expect(() => renameProject(id, "   ")).toThrow(/needs a name/);
    expect(() => renameProject("nope", "B")).toThrow(/no longer saved/);
    expect(loadProject(id).name).toBe("A");
  });
});

describe("diagram file names", () => {
  it("builds a safe name with the chosen extension", () => {
    expect(diagramFileName("SIR with <b>demography</b>", "svg")).toBe("SIR_with_b_demography_b_diagram.svg");
    expect(diagramFileName("", "png")).toBe("model_diagram.png");
  });
});
