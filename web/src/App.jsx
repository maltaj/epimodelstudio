import GlossaryPanel from "./components/Glossary.jsx";
import About from "./components/About.jsx";
import Limits from "./components/Limits.jsx";
import Evidence from "./components/Evidence.jsx";
import Advisor from "./components/Advisor.jsx";
import Projects from "./components/Projects.jsx";
import DataTab from "./components/DataTab.jsx";
import FitResults from "./components/FitResults.jsx";
import { buildJob, buildSettings, isStale, JOB_SCHEMA, ticksOf } from "./fitting.js";
import { cleanLayout, MAX_FILE_BYTES, diagramFileName, downloadBlob, downloadJson, fileNameFor, hasProject, loadProject, projectFile, readProjectFile, saveProject } from "./projects.js";
import { useEffect, useMemo, useReducer, useRef, useState } from "react";
import Canvas from "./components/Canvas.jsx";
import { SelectionPanel, ParametersPanel, SetupPanel, ChecksPanel } from "./components/Inspector.jsx";
import Results from "./components/Findings.jsx";
import { api } from "./api.js";
import { useAnalysis, useFitPreview, useFitRun, useValidation } from "./hooks.js";
import { modelFromAny, toDoc } from "./model/ops.js";
import * as O from "./model/ops.js";
import { initialState, reducer } from "./model/reducer.js";

const PLAIN_BLANK = "__plain_blank", PLAIN_SIR = "__plain_sir";
const DRAFT = "epimodel.draft.v1";

function loadDraft() {
  try {
    const raw = localStorage.getItem(DRAFT);
    return raw ? modelFromAny(JSON.parse(raw)) : null;
  } catch {
    return null;       // storage blocked or the draft is damaged: start fresh
  }
}

const DRAFT_LAYOUT = "epimodel.draft.layout.v1";      // where labels and markers were dragged; kept next to the draft so a reload looks the same

function loadDraftLayout() {
  try {
    const raw = localStorage.getItem(DRAFT_LAYOUT);
    return raw ? cleanLayout(JSON.parse(raw)) : null;
  } catch {
    return null;
  }
}

export default function App() {
  const [state, dispatch] = useReducer(reducer, undefined, () => {
    const draft = loadDraft();
    return draft ? initialState(draft) : { ...initialState(), notice: { kind: "info", text: "Starting point: a simple SIR model. Change it, pick another model from \u201CStart a model\u2026\u201D, or use the Advisor for suggestions." } };
  });
  const { model } = state;
  const [selection, setSelection] = useState(null);
  const [tab, setTab] = useState("model");
  const [helpTab, setHelpTab] = useState("source");
  const fileMenu = useRef(null);
  const [fit, setFit] = useState(null);       // the fitting part of the project: data, mapping, settings, last fit record (the Data tab fills it)
  const [projectId, setProjectId] = useState(null);       // the saved project being edited (null: not saved yet)
  const [showProjects, setShowProjects] = useState(false);
  const [startLayout, setStartLayout] = useState(() => (loadDraft() ? loadDraftLayout() : null));     // label and marker positions of a project that was just opened
  const layoutRef = useRef(null);
  const saveRef = useRef(() => {});
  const [resultTab, setResultTab] = useState("findings");
  const [term, setTerm] = useState(null);
  const openTerm = (id) => { setTerm(null); setTimeout(() => setTerm(id), 0); setTab("help"); setHelpTab("glossary"); };
  const [templates, setTemplates] = useState([]);
  const [advising, setAdvising] = useState(false);
  const validation = useValidation(model);
  const { run, start, cancel } = useAnalysis();
  const fileInput = useRef(null);
  // Fitting: what the server would do with the data as chosen (checked as you go), and the fit itself. These live here, not in the tab, so a fit goes on while another tab is open.
  const previewJob = useMemo(() => (fit && fit.data && fit.spec && validation.status === "ok" ? { schema: JOB_SCHEMA, model: toDoc(model), data: fit.data, spec: fit.spec } : null), [fit && fit.data, fit && fit.spec, model, validation.status]);
  const previewState = useFitPreview(previewJob);
  const fitRun = useFitRun();
  const runner = useMemo(() => ({
    run: fitRun.run, cancel: fitRun.cancel,
    begin: () => fitRun.start(buildJob(toDoc(model), { ...fit, settings: buildSettings(ticksOf(fit.settings, "parameters"), ticksOf(fit.settings, "initial"), fit.settings || {}) })),
    rebuild: () => fitRun.restore(toDoc(model), fit.record),
  }), [fitRun.run, fitRun.cancel, fitRun.start, fitRun.restore, model, fit]);
  useEffect(() => {          // a finished fit is kept with the project
    if (fitRun.run.phase === "done" && fitRun.run.record) setFit((f) => (f ? { ...f, record: fitRun.run.record } : f));
  }, [fitRun.run.phase, fitRun.run.record]);
  const setTick = (name, patch) => setFit((f) => {
    const s = (f && f.settings) || {};
    const next = { ...(s.parameters || {}) };
    if (patch === null) delete next[name]; else next[name] = { ...(next[name] || {}), ...patch };
    return { ...(f || {}), settings: { ...s, parameters: next } };
  });
  const fitCtx = fit && fit.data ? { ticks: ticksOf(fit.settings, "parameters"), setTick } : null;

  useEffect(() => { api.templates().then(setTemplates).catch(() => {}); }, []);
  useEffect(() => {
    try { localStorage.setItem(DRAFT, JSON.stringify(toDoc(model))); } catch { /* private mode: no autosave */ }
  }, [model]);
  useEffect(() => {      // moving a label changes no model, so the layout is written when the page is hidden or closed
    const keep = () => {
      try { if (layoutRef.current) localStorage.setItem(DRAFT_LAYOUT, JSON.stringify(layoutRef.current.get())); } catch { /* private mode */ }
    };
    const onHide = () => { if (document.visibilityState === "hidden") keep(); };
    window.addEventListener("pagehide", keep);
    document.addEventListener("visibilitychange", onHide);
    return () => { window.removeEventListener("pagehide", keep); document.removeEventListener("visibilitychange", onHide); };
  }, []);
  useEffect(() => {      // another tab of this browser changed the shared draft: the later change wins, so say so
    const onStorage = (e) => {
      if (e.key === DRAFT && e.newValue && e.newValue !== JSON.stringify(toDoc(model)))
        dispatch({ type: "notify", notice: { kind: "info", text: "The working draft was changed in another tab of this browser. Both tabs share one draft and the latest change is the one kept. Use File > Export project to keep a copy of this tab's work." } });
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [model]);
  useEffect(() => { if (run.phase === "done") setResultTab("findings"); }, [run.phase]);
  useEffect(() => {
    if (selection?.kind === "node" && !model.compartments.includes(selection.id)) setSelection(null);
    if (selection?.kind === "edge" && !model.flows[selection.index]) setSelection(null);
  }, [model, selection]);
  useEffect(() => { if (selection) setTab("model"); }, [selection]);

  useEffect(() => {
    const onKey = (e) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
      if (typing || !(e.ctrlKey || e.metaKey)) return;
      const k = e.key.toLowerCase();
      if (k === "s") { e.preventDefault(); saveRef.current(); }
      if (k === "z" && !e.shiftKey) { e.preventDefault(); dispatch({ type: "undo" }); }
      if ((k === "z" && e.shiftKey) || k === "y") { e.preventDefault(); dispatch({ type: "redo" }); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const replaceModel = (m, notice, layout = null, id = null, fitPart = null) => {
    if (state.dirty && !window.confirm("Replace the model you are editing? Your unsaved changes will be lost (you can still undo right after).")) return false;
    setStartLayout(layout);
    setProjectId(id);
    setFit(fitPart);
    dispatch({ type: "load", model: m, notice });
    setSelection(null);
    return true;
  };

  const saveCurrent = (name, id) => {
    const named = name && name !== model.name ? { ...model, name } : model;
    const layout = layoutRef.current ? layoutRef.current.get() : null;
    const saved = saveProject({ id, name: named.name, doc: toDoc(named), layout, fit });      // throws a readable message when the browser refuses
    if (named !== model) dispatch({ type: "setName", name: named.name });
    setProjectId(saved);
    dispatch({ type: "saved", notice: { kind: "info", text: `Saved \u201C${named.name}\u201D in this browser. Use File > Export project to keep a copy as a file.` } });
  };
  const quickSave = () => {
    if (projectId && hasProject(projectId)) {
      try { saveCurrent(model.name, projectId); } catch (e) { dispatch({ type: "notify", notice: { kind: "error", text: e.message } }); }
    } else setShowProjects(true);
  };
  const openProject = (id) => {
    const p = loadProject(id);
    if (!p) return;
    try {
      if (replaceModel(modelFromAny(p.doc), { kind: "info", text: `Opened \u201C${p.name}\u201D.` }, p.layout, id, p.fit)) { setSource(null); setShowProjects(false); }
    } catch (e) { dispatch({ type: "notify", notice: { kind: "error", text: e.message } }); }
  };

  const [source, setSource] = useState(null);
  const chooseTemplate = async (name) => {
    if (!name) return;
    try {
      const doc = await api.template(name);
      setSource((templates.find((t) => t.name === name) || {}).evidence || null);
      replaceModel(modelFromAny(doc), { kind: "info", text: `Loaded the template "${doc.model.name}". Change anything you like.` });
    } catch (e) { dispatch({ type: "notify", notice: { kind: "error", text: e.message } }); }
  };

  const startBlank = () => { setSource(null); replaceModel(O.blankModel(), { kind: "info", text: "Started a blank model. Add a compartment, then connect two with an arrow." }); };
  const startSir = () => { setSource(null); replaceModel(O.emptyModel(), { kind: "info", text: "Started a simple SIR model. Change anything you like." }); };

  const importFile = async (file) => {
    if (!file) return;
    try {
      if (file.size > MAX_FILE_BYTES) throw new Error("That file is too large to be a model or project file.");
      const obj = JSON.parse(await file.text());
      const proj = readProjectFile(obj);                  // null when it is a plain model file
      const imported = modelFromAny(proj ? proj.doc : obj);
      setSource(null);
      replaceModel(imported, { kind: "info", text: proj ? `Opened the project file ${file.name}. Use Save to keep it in this browser.` : `Imported ${file.name}.` }, proj ? proj.layout : null, null, proj ? proj.fit : null);
    } catch (e) {
      dispatch({ type: "notify", notice: { kind: "error", text: e instanceof SyntaxError ? "That file is not valid JSON." : e.message } });
    }
  };

  // Export model: the plain model file (schema epimodel-model/2), the same file the engine reads.
  const exportFile = () => downloadJson(toDoc(model), fileNameFor(model.name));
  // Export project: the model plus where labels and markers were dragged, so it opens looking the same.
  const exportProject = () => {
    const layout = layoutRef.current ? layoutRef.current.get() : null;
    downloadJson(projectFile({ name: model.name, doc: toDoc(model), layout, fit }), fileNameFor(model.name));
  };
  const exportDiagram = async (format) => {
    try {
      downloadBlob(await api.diagram(toDoc(model), format), diagramFileName(model.name, format));
    } catch (e) { dispatch({ type: "notify", notice: { kind: "error", text: `The diagram could not be exported. ${e.message}` } }); }
  };
  const exportSaved = (id) => {
    const p = loadProject(id);
    if (p) downloadJson(projectFile({ name: p.name, doc: p.doc, layout: p.layout, fit: p.fit }), fileNameFor(p.name));
  };

  const busy = run.phase === "submitting" || run.phase === "queued" || run.phase === "running";
  const canRun = validation.status === "ok" && !busy;
  const nProblems = (validation.status === "error" ? 1 : 0) + validation.warnings.length;
  const tabs = useMemo(() => [["model", "Model"], ["setup", nProblems ? `Setup (${nProblems})` : "Setup"], ["data", fit && fit.data ? "Data \u2022" : "Data"], ["help", "Help"]], [nProblems, fit && fit.data]);
  const closeMenu = () => { if (fileMenu.current) fileMenu.current.open = false; };
  saveRef.current = quickSave;
  const stepHint = model.compartments.length === 0 ? "Step 1 of 3: build your model. Pick one from Start a model, or add compartments on the canvas."
    : validation.status === "offline" ? "The analysis server can't be reached. Check your connection."
    : validation.status === "error" ? "Step 2 of 3: check your model. Fix the problems under Setup."
    : busy ? "Running the analysis\u2026"
    : run.phase === "done" ? "Done. Read the findings below, or change the model and run it again."
    : "Step 3 of 3: press Run analysis.";

  return (
    <div className="app">
      <header>
        <h1>Epidemic Model Studio</h1>
        <select aria-label="Start from a template" value="" onChange={(e) => { const v = e.target.value; if (v === PLAIN_BLANK) startBlank(); else if (v === PLAIN_SIR) startSir(); else chooseTemplate(v); }}>
          <option value="">Start a model…</option>
          <optgroup label="Plain">
            <option value={PLAIN_BLANK}>Blank canvas (draw your own)</option>
            <option value={PLAIN_SIR}>Simple SIR</option>
          </optgroup>
          {[...new Map(templates.map((t) => [t.category, t.category_title]))].map(([cat, title]) => (
            <optgroup key={cat} label={title}>
              {templates.filter((t) => t.category === cat).map((t) => <option key={t.name} value={t.name}>{t.family_of ? "\u21B3 " : ""}{t.title}</option>)}
            </optgroup>
          ))}
        </select>
        <button className="accent" onClick={() => setAdvising(true)} title="Answer a few questions and get suggested starting models">Advisor</button>
        <details className="filemenu" ref={fileMenu}>
          <summary>File</summary>
          <div className="menu">
            <button onClick={() => { closeMenu(); quickSave(); }} title="Save this model in this browser (Ctrl+S)">Save</button>
            <button onClick={() => { closeMenu(); setShowProjects(true); }} title="Open, save or delete projects kept in this browser">Projects…</button>
            <button onClick={() => { closeMenu(); startBlank(); }} title="Start from an empty canvas">New</button>
            <button onClick={() => { closeMenu(); fileInput.current.click(); }} title="Open a project file or a model file from your computer">Import…</button>
            <button onClick={() => { closeMenu(); exportFile(); }} title="Download the model as a plain model file (no layout)">Export model</button>
            <button onClick={() => { closeMenu(); exportProject(); }} title="Download the model and its layout as a project file">Export project</button>
            <button onClick={() => { closeMenu(); exportDiagram("svg"); }} title="Download the diagram as a vector picture for papers and slides. The server draws it with the program's own layout; boxes you have moved keep their positions.">Export diagram (SVG)</button>
            <button onClick={() => { closeMenu(); exportDiagram("png"); }} title="Download the diagram as a PNG picture. The server draws it with the program's own layout; boxes you have moved keep their positions.">Export diagram (PNG)</button>
          </div>
        </details>
        <input ref={fileInput} type="file" accept=".json,application/json" hidden onChange={(e) => { importFile(e.target.files[0]); e.target.value = ""; }} />
        <button aria-label="Undo" disabled={!state.past.length} onClick={() => dispatch({ type: "undo" })}>↶</button>
        <button aria-label="Redo" disabled={!state.future.length} onClick={() => dispatch({ type: "redo" })}>↷</button>
        <span className="grow" />
        <span className="status" aria-live="polite">{validation.status === "checking" ? "checking…" : validation.status === "ok" ? "valid" : validation.status === "offline" ? "offline" : "needs attention"}</span>
        <button className="primary" disabled={!canRun} onClick={() => start(model)} title={canRun ? "Analyse this model" : "Fix the problems under Checks first"}>Run analysis</button>
      </header>
      {showProjects && <Projects modelName={model.name} currentId={hasProject(projectId) ? projectId : null} onSave={saveCurrent} onOpen={openProject} onExport={exportSaved} onImport={() => fileInput.current.click()} onRenamed={(id, name) => { if (id === projectId) dispatch({ type: "setName", name }); }} onClose={() => setShowProjects(false)} />}
      {advising && <Advisor onClose={() => setAdvising(false)} onUse={async (name) => { await chooseTemplate(name); setAdvising(false); }} />}
      <div className="stephint" role="status">{stepHint}</div>
      {state.notice && <div className={"banner " + state.notice.kind} role="status">{state.notice.text} <button className="icon" aria-label="Dismiss" onClick={() => dispatch({ type: "dismissNotice" })}>×</button></div>}
      <main>
        <section className="left">
          <Canvas model={model} selection={selection} onSelect={setSelection} dispatch={dispatch} fitKey={state.loads} layoutRef={layoutRef} startLayout={startLayout} />
          <Results run={run} onCancel={cancel} tab={resultTab} setTab={setResultTab} onTerm={openTerm} />
          {fit && fit.record && <FitResults record={fit.record} stale={isStale(fit.record, validation.summary && validation.summary.hash)} run={fitRun.run} onRebuild={runner.rebuild} onTerm={openTerm} />}
        </section>
        <aside>
          <div className="tabs" role="tablist">
            {tabs.map(([k, t]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{t}</button>)}
          </div>
          {tab === "model" && <>
            <SelectionPanel model={model} selection={selection} dispatch={dispatch} onSelect={setSelection} />
            <h3 className="panelhead">Parameters</h3>
            <ParametersPanel model={model} dispatch={dispatch} fitCtx={fitCtx} />
          </>}
          {tab === "setup" && <>
            <ChecksPanel model={model} validation={validation} dispatch={dispatch} />
            <h3 className="panelhead">Setup</h3>
            <SetupPanel model={model} dispatch={dispatch} />
          </>}
          <div hidden={tab !== "data"}><DataTab model={model} fit={fit} setFit={setFit} preview={previewState.preview} previewState={previewState} validationOk={validation.status === "ok"} runner={runner} onOpenSetup={() => setTab("setup")} /></div>
          {tab === "help" && <>
            <div className="seg" role="group" aria-label="Help topic">
              <button className={helpTab === "source" ? "on" : ""} onClick={() => setHelpTab("source")}>Source</button>
              <button className={helpTab === "glossary" ? "on" : ""} onClick={() => setHelpTab("glossary")}>Glossary</button>
              <button className={helpTab === "limits" ? "on" : ""} onClick={() => setHelpTab("limits")}>Limits</button>
              <button className={helpTab === "about" ? "on" : ""} onClick={() => setHelpTab("about")}>About</button>
            </div>
            {helpTab === "source" && <Evidence info={source} title={model.name} />}
            {helpTab === "glossary" && <GlossaryPanel focus={term} />}
            {helpTab === "limits" && <Limits />}
            {helpTab === "about" && <About model={model} validation={validation} run={run} />}
          </>}
        </aside>
      </main>
    </div>
  );
}
