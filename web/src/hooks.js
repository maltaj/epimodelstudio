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

/** What a fit would do, asked of the server shortly after the last change. `job` is null while there is nothing to check. */
export function useFitPreview(job, delay = 500) {
  const [state, setState] = useState({ preview: null, error: null, checking: false });
  const key = job ? JSON.stringify(job) : null;
  useEffect(() => {
    if (!key) { setState({ preview: null, error: null, checking: false }); return undefined; }
    const ctl = new AbortController();
    setState((s) => ({ ...s, checking: true }));
    const t = setTimeout(async () => {
      try {
        const preview = await api.fitPreview(JSON.parse(key), ctl.signal);
        setState({ preview, error: null, checking: false });
      } catch (e) {
        if (e.name === "AbortError") return;
        setState({ preview: null, error: e.message, checking: false });
      }
    }, delay);
    return () => { clearTimeout(t); ctl.abort(); };
  }, [key, delay]);
  return state;
}

/** Start a fit and follow it. A reload keeps the job (its id is remembered for this tab), because a fit can take longer than a visit. */
export function useFitRun(pollMs = 2000) {
  const [run, setRun] = useState({ phase: "idle", id: null, job: null, error: null, record: null });
  const timer = useRef(null);
  const alive = useRef(true);
  const gen = useRef(0);
  const KEY = "epimodel.fit.job";
  const remember = (id) => { try { id ? sessionStorage.setItem(KEY, id) : sessionStorage.removeItem(KEY); } catch { /* storage blocked */ } };
  useEffect(() => () => { alive.current = false; clearTimeout(timer.current); }, []);

  const poll = useCallback(async (id, g) => {
    try {
      const job = await api.fit(id);
      if (!alive.current || g !== gen.current) return;
      if (job.status === "done") {
        let record = null;
        try { record = await api.fitFile(id, "fit_record.json"); } catch { /* the report still exists */ }
        if (!alive.current || g !== gen.current) return;
        remember(null);
        return setRun({ phase: "done", id, job, error: null, record });
      }
      if (job.status === "failed" || job.status === "timeout" || job.status === "cancelled") { remember(null); return setRun({ phase: "failed", id, job, error: job.error, record: null }); }
      setRun({ phase: job.status, id, job, error: null, record: null });
      timer.current = setTimeout(() => poll(id, g), pollMs);
    } catch (e) {
      if (!alive.current || g !== gen.current) return;
      remember(null);
      setRun({ phase: "failed", id, job: null, error: e.status === 404 ? "The server no longer has this fit (it may have been stopped or expired)." : e.message, record: null });
    }
  }, [pollMs]);

  useEffect(() => {              // after a reload, pick up the fit that was running
    let old = null;
    try { old = sessionStorage.getItem(KEY); } catch { /* storage blocked */ }
    if (old) { const g = ++gen.current; setRun({ phase: "running", id: old, job: null, error: null, record: null }); poll(old, g); }
  }, [poll]);

  const start = useCallback(async (job) => {
    clearTimeout(timer.current);
    const g = ++gen.current;
    setRun({ phase: "submitting", id: null, job: null, error: null, record: null });
    try {
      const r = await api.fitSubmit(job);
      if (!alive.current || g !== gen.current) { api.fitRemove(r.id).catch(() => {}); return; }
      remember(r.id);
      poll(r.id, g);
    } catch (e) {
      if (alive.current && g === gen.current) setRun({ phase: "failed", id: null, job: null, error: e.message, record: null });
    }
  }, [poll]);

  /** Rebuild the figure, report and downloads of a saved fit (the server checks the record and does not fit again). `model` is the model document the fit was made on. */
  const restore = useCallback(async (model, record) => {
    clearTimeout(timer.current);
    const g = ++gen.current;
    setRun({ phase: "submitting", id: null, job: null, error: null, record: null });
    try {
      const r = await api.fitRestore(model, record);
      if (!alive.current || g !== gen.current) { api.fitRemove(r.id).catch(() => {}); return; }
      remember(r.id);
      poll(r.id, g);
    } catch (e) {
      if (alive.current && g === gen.current) setRun({ phase: "failed", id: null, job: null, error: e.message, record: null });
    }
  }, [poll]);

  const cancel = useCallback(async () => {
    clearTimeout(timer.current);
    gen.current += 1;
    const id = run.id;
    remember(null);
    setRun({ phase: "idle", id: null, job: null, error: null, record: null });
    if (id) { try { await api.fitRemove(id); } catch { /* already gone */ } }
  }, [run.id]);

  const reset = useCallback(() => { clearTimeout(timer.current); gen.current += 1; remember(null); setRun({ phase: "idle", id: null, job: null, error: null, record: null }); }, []);
  return { run, start, restore, cancel, reset };
}
