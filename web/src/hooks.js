import { useEffect, useRef, useState, useCallback } from "react";
import { api } from "./api.js";
import { toDoc } from "./model/ops.js";

/** Ask the server whether the model is valid, shortly after the last edit. The server is the only judge. */
export function useValidation(model, delay = 400) {
  const [state, setState] = useState({ status: "checking", error: null, warnings: [], summary: null });
  useEffect(() => {
    const ctl = new AbortController();
    setState((s) => ({ ...s, status: "checking" }));
    const t = setTimeout(async () => {
      try {
        const r = await api.validate(toDoc(model), ctl.signal);
        setState({ status: "ok", error: null, warnings: r.summary.warnings || [], summary: r.summary });
      } catch (e) {
        if (e.name === "AbortError") return;
        setState({ status: e.status === 0 ? "offline" : "error", error: e.message, warnings: [], summary: null });
      }
    }, delay);
    return () => {
      clearTimeout(t);
      ctl.abort();
    };
  }, [model, delay]);
  return state;
}

/** Start an analysis and follow it until it finishes. */
export function useAnalysis(pollMs = 1500) {
  const [run, setRun] = useState({ phase: "idle", id: null, job: null, error: null, started: null });
  const timer = useRef(null);
  const alive = useRef(true);
  const gen = useRef(0);          // bumped on every start and cancel, so answers to an abandoned run are ignored
  const active = useRef(null);    // the job this tab is waiting for; it is removed when abandoned, so it never holds a server slot
  const KEY = "epimodel.job";
  const remember = (id) => { active.current = id; try { id ? sessionStorage.setItem(KEY, id) : sessionStorage.removeItem(KEY); } catch { /* storage blocked */ } };
  useEffect(() => {               // a reload leaves the previous job running on the server: end it
    try { const old = sessionStorage.getItem(KEY); if (old) { sessionStorage.removeItem(KEY); api.remove(old).catch(() => {}); } } catch { /* storage blocked */ }
  }, []);
  useEffect(() => () => {
    alive.current = false;
    clearTimeout(timer.current);
  }, []);

  const poll = useCallback(
    async (id, started, g) => {
      try {
        const job = await api.analysis(id);
        if (!alive.current || g !== gen.current) return;
        if (job.status === "done") { remember(null); return setRun({ phase: "done", id, job, error: null, started }); }
        if (job.status === "failed" || job.status === "timeout") { remember(null); return setRun({ phase: "failed", id, job, error: job.error, started }); }
        setRun({ phase: job.status, id, job, error: null, started });
        timer.current = setTimeout(() => poll(id, started, g), pollMs);
      } catch (e) {
        if (alive.current && g === gen.current) setRun({ phase: "failed", id, job: null, error: e.message, started });
      }
    },
    [pollMs]
  );

  const start = useCallback(
    async (model) => {
      clearTimeout(timer.current);
      const g = ++gen.current;
      const started = Date.now();
      setRun({ phase: "submitting", id: null, job: null, error: null, started });
      if (active.current) { const old = active.current; remember(null); await api.remove(old).catch(() => {}); }    // a new run replaces the unfinished one
      if (g !== gen.current) return;
      try {
        const r = await api.submit(toDoc(model));
        if (!alive.current || g !== gen.current) { api.remove(r.id).catch(() => {}); return; }   // cancelled while submitting
        remember(r.id);
        poll(r.id, started, g);
      } catch (e) {
        if (alive.current && g === gen.current) setRun({ phase: "failed", id: null, job: null, error: e.message, started });
      }
    },
    [poll]
  );

  const cancel = useCallback(async () => {
    clearTimeout(timer.current);
    gen.current += 1;
    const id = run.id || active.current;
    remember(null);
    setRun({ phase: "idle", id: null, job: null, error: null, started: null });
    if (id) {
      try {
        await api.remove(id);
      } catch {
        /* already gone */
      }
    }
  }, [run.id]);

  return { run, start, cancel };
}


let glossaryCache = null;
/** The glossary entries (loaded once). `byId` is an object, `list` the entries in order; both empty until loaded. */
export function useGlossary() {
  const [g, setG] = useState(glossaryCache);
  useEffect(() => {
    if (glossaryCache) return;
    let live = true;
    api.glossary().then((list) => { glossaryCache = { list, byId: Object.fromEntries(list.map((e) => [e.id, e])) }; if (live) setG(glossaryCache); }).catch(() => {});
    return () => { live = false; };
  }, []);
  return g || { list: [], byId: {} };
}
