import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import NumberInput from "./NumberInput.jsx";
import { blockers, budgetText, stockParts, toggleCompartment, defaultMapping, defaultSpec, mappingProblems, NOISE, progressText, QUANTITIES, SCALES, suggestBounds, ticksOf, TIME_UNITS, timeIsNumeric, withNoise, withOrigin } from "../fitting.js";

const MAX_FILE = 2000000;
const patchSeries = (spec, name, fn) => ({ ...spec, series: spec.series.map((s) => (s.name === name ? fn(s) : s)) });

/** The Data tab: a file, how its columns are read, how the counts were measured, what to fit, and the run. Every choice is kept in `fit` (saved with the project). */
export default function DataTab({ model, fit, setFit, preview, previewState, validationOk, runner, onOpenSetup }) {
  const [file, setFile] = useState(null);                     // {name, csv, inspect}: the file as read in this visit (the project keeps only the mapped columns)
  const [mapping, setMapping] = useState(null);
  const [group, setGroup] = useState({ column: "", mode: "one", value: "", confirmed: false });
  const [stepUnit, setStepUnit] = useState("day");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const [notes, setNotes] = useState([]);
  const input = useRef(null);
  const run = runner.run;
  const running = ["submitting", "queued", "running"].includes(run.phase);

  const choose = async (f) => {
    if (!f) return;
    setProblem(null); setNotes([]);
    if (f.size > MAX_FILE) { setProblem("That file is larger than 2 MB. Keep only the columns and rows you need and try again."); return; }
    setBusy(true);
    try {
      const csv = await f.text();
      const inspect = await api.dataInspect(csv);
      setFile({ name: f.name, csv, inspect });
      setMapping(defaultMapping(inspect));
      setGroup({ column: "", mode: "one", value: "", confirmed: false });
    } catch (e) { setProblem(e.message); } finally { setBusy(false); }
  };

  const groupCol = file && group.column ? file.inspect.columns.find((c) => c.name === group.column) : null;
  const fullMapping = useMemo(() => {
    if (!mapping) return null;
    const m = { time: mapping.time, series: mapping.series.map((s) => ({ column: s.column, name: s.name, quantity: s.quantity })) };
    if (groupCol && groupCol.values) {
      if (group.mode === "one" && group.value) m.filter = [{ column: group.column, value: group.value }];
      if (group.mode === "sum") m.sum_over = { column: group.column, groups: groupCol.values };
    }
    return m;
  }, [mapping, group, groupCol]);
  const groupProblem = groupCol && group.mode === "one" && !group.value ? "Choose which group to use." : groupCol && group.mode === "sum" && !group.confirmed ? "Confirm that the groups do not overlap." : null;
  const problems = file ? [...mappingProblems(mapping, file.inspect), ...(groupProblem ? [groupProblem] : [])] : [];

  const read = async () => {
    setBusy(true); setProblem(null);
    try {
      const r = await api.dataRead(file.csv, fullMapping, timeIsNumeric(file.inspect, mapping) ? stepUnit : undefined);
      setNotes(r.notes || []);
      setFit((f) => ({ ...(f || {}), data: r.data, mapping: fullMapping, spec: defaultSpec(r.data, f && f.spec), confirmed: null, record: null }));
    } catch (e) { setProblem(e.message); } finally { setBusy(false); }
  };

  const spec = fit && fit.spec;
  const setSpec = (fn) => setFit((f) => ({ ...f, spec: fn(f.spec), confirmed: null }));
  const options = { profile: true, region: true, identifiability: true, time_budget_s: preview ? preview.budget.default_s : 1800, ...((fit && fit.options) || {}) };
  const setOptions = (patch) => setFit((f) => ({ ...f, options: { ...options, ...patch } }));
  const initial = ticksOf(fit && fit.settings, "initial");
  const setInitial = (c, patch) => setFit((f) => {
    const s = f.settings || {};
    const cur = (s.initial || {})[c];
    const next = { ...(s.initial || {}) };
    if (patch === null) delete next[c]; else next[c] = { ...(cur || {}), ...patch };
    return { ...f, settings: { ...s, initial: next } };
  });
  const why = blockers({ fit, preview, previewError: previewState.error, validationOk });
  const stale = fit && fit.record && preview && fit.record.hashes && fit.record.hashes.model !== preview.model_hash;
  const sameAsPreview = (c) => c && preview && c.spec_sha256 === preview.spec_sha256 && c.data_sha256 === preview.data_sha256;

  return (
    <div className="panel datatab">
      <h4>1. Your data file</h4>
      <p className="hint">A CSV file with one row per date. The file is sent to the server to be read, and the server keeps nothing of it. Only the columns you choose below are kept, in the project.</p>
      <input ref={input} type="file" accept=".csv,.tsv,.txt,text/csv,text/plain" hidden onChange={(e) => { choose(e.target.files[0]); e.target.value = ""; }} />
      <button onClick={() => input.current.click()} disabled={busy || running}>{file || (fit && fit.data) ? "Choose another file…" : "Choose a CSV file…"}</button>
      {problem && <div className="note bad" role="alert">{problem}</div>}
      {fit && fit.data && !file && (
        <div className="note" role="status">This project already holds data: {fit.data.series.map((s) => s.name).join(", ")}, {fit.data.time.length} rows, from {fit.data.time[0]} to {fit.data.time[fit.data.time.length - 1]}. Choose the file again only to read it differently.</div>
      )}
      {file && (
        <>
          <div className="note" role="status"><b>{file.name}</b>: {file.inspect.n_rows} rows, {file.inspect.headers.length} columns.</div>
          <div className="previewtable" tabIndex={0} aria-label="First rows of the file">
            <table><thead><tr>{file.inspect.headers.map((h) => <th key={h}>{h}</th>)}</tr></thead>
              <tbody>{file.inspect.preview.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table>
          </div>
          {file.inspect.repeats_hint && <div className="note warn">{file.inspect.repeats_hint}</div>}

          <h4>2. Which columns</h4>
          {mapping && (
            <>
              <label>The column with the dates or times
                <select aria-label="Time column" value={mapping.time} onChange={(e) => setMapping({ ...mapping, time: e.target.value })}>
                  <option value="">Choose…</option>{file.inspect.headers.map((h) => <option key={h} value={h}>{h}</option>)}
                </select></label>
              {timeIsNumeric(file.inspect, mapping) && (
                <label>One step of that column is one
                  <select aria-label="Time step" value={stepUnit} onChange={(e) => setStepUnit(e.target.value)}>{TIME_UNITS.map((u) => <option key={u} value={u}>{u}</option>)}</select></label>
              )}
              {mapping.series.map((s, i) => {
                const set = (patch) => setMapping({ ...mapping, series: mapping.series.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
                return (
                  <div className="pcard dcard" key={i}>
                    <div className="pfield"><span className="cap">Column of counts</span>
                      <select aria-label={`Data column ${i + 1}`} value={s.column} onChange={(e) => set({ column: e.target.value, name: s.name === s.column ? e.target.value : s.name })}>
                        {file.inspect.headers.filter((h) => h !== mapping.time).map((h) => <option key={h} value={h}>{h}</option>)}</select></div>
                    <div className="pfield"><span className="cap">Call it</span>
                      <input aria-label={`Series name ${i + 1}`} value={s.name} maxLength={60} onChange={(e) => set({ name: e.target.value })} /></div>
                    <button className="icon pdel" aria-label={`Remove ${s.name}`} onClick={() => setMapping({ ...mapping, series: mapping.series.filter((_, j) => j !== i) })}>×</button>
                    <div className="pfield pwide"><span className="cap">It measures</span>
                      <select aria-label={`Quantity ${i + 1}`} value={s.quantity} onChange={(e) => set({ quantity: e.target.value })}>
                        {Object.entries(QUANTITIES).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
                        <optgroup label="People in a compartment at the time of the row">{model.compartments.map((c) => <option key={c} value={c}>{c}</option>)}</optgroup>
                        {stockParts(s.quantity).length > 1 && <option value={s.quantity}>{`The sum ${s.quantity.split("+").join(" + ")}`}</option>}
                      </select>
                      {stockParts(s.quantity).length > 0 && (
                        <div className="sumbox" role="group" aria-label={`Compartments added up for ${s.name}`}>
                          <span className="hint">The count is the sum of these compartments (for example cases = I + R + D):</span>
                          {model.compartments.map((c) => (
                            <label className="check" key={c}><input type="checkbox" checked={stockParts(s.quantity).includes(c)}
                              onChange={() => set({ quantity: toggleCompartment(s.quantity, c, model.compartments) })} /> {c}</label>
                          ))}
                        </div>
                      )}</div>
                  </div>
                );
              })}
              <button onClick={() => { const used = new Set(mapping.series.map((s) => s.column)); const next = file.inspect.columns.find((c) => c.kind === "number" && c.name !== mapping.time && !used.has(c.name)); if (next) setMapping({ ...mapping, series: [...mapping.series, { column: next.name, name: next.name, quantity: "new_infections" }] }); }}
                disabled={mapping.series.length >= 6}>+ Add a column of counts</button>

              <details className="groupbox" open={!!group.column}>
                <summary>Does each date have several rows, one per place or group?</summary>
                <p className="hint">Either use one group, or add the groups up. Adding up needs your confirmation, because a total row beside its parts would be counted twice.</p>
                <label>The column that names the group
                  <select aria-label="Group column" value={group.column} onChange={(e) => setGroup({ column: e.target.value, mode: "one", value: "", confirmed: false })}>
                    <option value="">None: one row per date</option>
                    {file.inspect.columns.filter((c) => c.values).map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}</select></label>
                {groupCol && groupCol.values && (
                  <>
                    <div className="seg" role="group" aria-label="Use one group or add them up">
                      <button className={group.mode === "one" ? "on" : ""} onClick={() => setGroup({ ...group, mode: "one", confirmed: false })}>Use one group</button>
                      <button className={group.mode === "sum" ? "on" : ""} onClick={() => setGroup({ ...group, mode: "sum", confirmed: false })}>Add all groups up</button>
                    </div>
                    {group.mode === "one"
                      ? <label>Group <select aria-label="Group to use" value={group.value} onChange={(e) => setGroup({ ...group, value: e.target.value })}><option value="">Choose…</option>{groupCol.values.map((v) => <option key={v} value={v}>{v}</option>)}</select></label>
                      : <label className="check"><input type="checkbox" checked={group.confirmed} onChange={(e) => setGroup({ ...group, confirmed: e.target.checked })} />
                          These {groupCol.values.length} groups do not overlap and none is a total of the others: {groupCol.values.join(", ")}</label>}
                  </>
                )}
                <p className="hint">If one column names what each row measures (for example cases and deaths in the same column), spread them into separate columns in your spreadsheet first.</p>
              </details>
              {problems.length > 0 && <ul className="problems" role="status">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
              <button className="primary" disabled={busy || problems.length > 0 || running} onClick={read}>{busy ? "Reading…" : "Read the file with these choices"}</button>
              {notes.map((n, i) => <div className="note warn" key={i}>{n}</div>)}
            </>
          )}
        </>
      )}

      {fit && fit.data && spec && (
        <>
          <h4>3. How the counts were measured</h4>
          {spec.series.map((e) => {
            const q = fit.data.series.find((s) => s.name === e.name).quantity;
            const set = (fn) => setSpec((sp) => patchSeries(sp, e.name, fn));
            const pf = (key, label, min, max) => (
              <div className="pfield"><span className="cap">{label}</span>
                <span className="dur"><NumberInput label={`${label} of ${e.name}`} min={min} value={e[key].value} onCommit={(x) => set((s) => ({ ...s, [key]: { ...s[key], value: x, start: x } }))} />
                  <label className="check"><input type="checkbox" checked={!!e[key].fit} onChange={(ev) => set((s) => ({ ...s, [key]: { ...s[key], fit: ev.target.checked, ...(ev.target.checked && max !== undefined ? { max } : {}) } }))} /> fit it</label></span></div>
            );
            return (
              <div className="obscard" key={e.name}>
                <b>{e.name}</b>
                {q === "new_infections" && (
                  <div className="pfield pwide"><span className="cap">What does a row's date mean? (no default: a shift of one period fits well and is wrong)</span>
                    <div className="seg" role="group" aria-label={`Meaning of the date for ${e.name}`}>
                      <button className={e.anchor === "start" ? "on" : ""} onClick={() => set((s) => ({ ...s, anchor: "start" }))}>The first day of the period</button>
                      <button className={e.anchor === "end" ? "on" : ""} onClick={() => set((s) => ({ ...s, anchor: "end" }))}>The last day of the period</button>
                    </div></div>
                )}
                {q === "cumulative_new_infections" && (
                  <div className="pfield"><span className="cap">Cases before the first date</span>
                    <NumberInput label={`Baseline of ${e.name}`} min={0} value={e.baseline ?? 0} onCommit={(x) => set((s) => ({ ...s, baseline: x }))} /></div>
                )}
                <div className="pfield pwide"><span className="cap">How the counts vary around the model</span>
                  <select aria-label={`Noise of ${e.name}`} value={e.noise} onChange={(ev) => setSpec((sp) => patchSeries(sp, e.name, (s) => withNoise(s, ev.target.value)))}>
                    {Object.entries(NOISE).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></div>
                {pf("reporting_fraction", "Share of cases that are reported", 0.000001, 1)}
                {e.noise === "negbin" && pf("dispersion", "Extra spread (0 is Poisson)", 0)}
                {e.noise === "gaussian" && <>
                  {pf("sigma", "Standard deviation", 0.000001)}
                  <div className="pfield"><span className="cap">Scale</span><select aria-label={`Scale of ${e.name}`} value={e.scale} onChange={(ev) => set((s) => ({ ...s, scale: ev.target.value }))}>
                    {Object.entries(SCALES).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></div></>}
              </div>
            );
          })}

          <h4>4. How your data will be read</h4>
          {previewState.checking && <p className="hint">Checking…</p>}
          {previewState.error && <div className="note bad" role="alert">{previewState.error}{/time unit|unspecified/i.test(previewState.error) && <> <button onClick={onOpenSetup}>Open Setup</button></>}</div>}
          {preview && (
            <>
              <ul className="reading">{preview.reading.map((r) => <li key={r.name}>{r.text}</li>)}</ul>
              {preview.notes.map((n, i) => <div className="note warn" key={i}>{n}</div>)}
              <p className="hint">{preview.n_observations} observations are compared with the model. Time zero is {preview.time_origin}.</p>
              <label className="check confirm"><input type="checkbox" checked={sameAsPreview(fit.confirmed)} disabled={running}
                onChange={(e) => setFit((f) => ({ ...f, confirmed: e.target.checked ? { spec_sha256: preview.spec_sha256, data_sha256: preview.data_sha256 } : null }))} />
                This is how my data should be read.</label>

              <h4>5. When the epidemic began</h4>
              <p className="hint">By default time zero is the first date in your file. If the epidemic started earlier, say how long before. Fitting this together with the starting number infected gives a very flat result, because the two trade off in early growth: fit one and fix the other.</p>
              <label className="check"><input type="checkbox" checked={!!spec.origin} disabled={running} onChange={(e) => setSpec((sp) => withOrigin(sp, e.target.checked ? {} : null))} /> The epidemic began before the first date</label>
              {spec.origin && (
                <div className="ticks">
                  <span className="dur"><NumberInput label="Time before the first date" min={0} value={spec.origin.value} onCommit={(x) => setSpec((sp) => withOrigin(sp, { value: x, ...(sp.origin.fit ? { start: x } : {}) }))} /> <span className="hint">{(preview.candidates && preview.candidates.time_unit) || "time units"}</span>
                    <label className="check"><input type="checkbox" checked={!!spec.origin.fit} onChange={(e) => setSpec((sp) => withOrigin(sp, { fit: e.target.checked }))} /> fit it</label></span>
                  {spec.origin.fit && <span className="bounds">{["min", "max", "start"].map((k) => <NumberInput key={k} label={`${k} of the time before the first date`} min={0} value={spec.origin[k]} onCommit={(x) => setSpec((sp) => withOrigin(sp, { [k]: x }))} />)}</span>}
                </div>
              )}

              <h4>6. Initial values to fit</h4>
              <p className="hint">Rates are ticked in the Model tab, under Parameters. Starting numbers of people can also be fitted.</p>
              {preview.candidates.initial.map((c) => {
                const t = initial[c.compartment];
                return (
                  <div className="ticks" key={c.key}>
                    <label className="check"><input type="checkbox" checked={!!t} onChange={(e) => setInitial(c.compartment, e.target.checked ? suggestBounds(c.value) : null)} /> {c.compartment} at time zero (now {c.value})</label>
                    {t && <span className="bounds">{["min", "max", "start"].map((k) => <NumberInput key={k} label={`${k} of ${c.compartment}`} min={0} value={t[k]} onCommit={(x) => setInitial(c.compartment, { [k]: x })} />)}</span>}
                  </div>
                );
              })}
            </>
          )}

          <h4>7. Fit</h4>
          <label className="check"><input type="checkbox" checked={options.profile} disabled={running} onChange={(e) => setOptions({ profile: e.target.checked })} /> Intervals for each estimate (profile likelihood)</label>
          <label className="check"><input type="checkbox" checked={options.region} disabled={running} onChange={(e) => setOptions({ region: e.target.checked })} /> A band around the fitted curve, and the range of R0</label>
          <label className="check"><input type="checkbox" checked={options.identifiability} disabled={running} onChange={(e) => setOptions({ identifiability: e.target.checked })} /> Check whether the data can separate the fitted quantities</label>
          {preview && (
            <label>Time allowed, in minutes (the work stops there; if the search for the best values is itself stopped the fit is NOT DECIDED, and a stopped interval calculation leaves the estimate without intervals)
              <NumberInput label="Time allowed in minutes" min={preview.budget.min_s / 60} value={Math.round(options.time_budget_s / 60)} onCommit={(m) => setOptions({ time_budget_s: Math.min(preview.budget.max_s, Math.max(preview.budget.min_s, Math.round(m * 60))) })} />
              <span className="hint"> {budgetText(options.time_budget_s)}; this server allows up to {budgetText(preview.budget.max_s)}.</span></label>
          )}
          {why.length > 0 && !running && <ul className="problems" role="status">{why.map((w) => <li key={w}>{w}</li>)}</ul>}
          {!running && <button className="primary" disabled={why.length > 0} onClick={() => runner.begin()}>Fit the model to the data</button>}
          {running && (
            <div className="note" role="status">{run.phase === "queued" ? "Waiting for the server…" : progressText(run.job && run.job.progress)} <button onClick={runner.cancel}>Cancel</button></div>
          )}
          {run.phase === "failed" && <div className="note bad" role="alert"><b>The fit did not finish.</b> {run.error}</div>}
          {fit.record && (
            <div className={"note " + (stale || fit.record.label !== "ESTIMATED" ? "warn" : "")} role="status">
              <b>{stale ? "Last fit (for an earlier version of this model): " : "Last fit: "}{fit.record.label}.</b>{" "}
              {stale ? "The model has changed since, so these numbers are not used. Fit again."
                : fit.record.label === "ESTIMATED" ? fit.record.statement
                : `Do not rely on these values. ${(fit.record.label_reasons || []).join(" ")}`}
              {!stale && <ul className="reading">{(fit.record.sentences || []).map((t, i) => <li key={i}>{t}</li>)}</ul>}
              {run.phase === "done" && run.id && !stale && <a href={api.fitFileUrl(run.id, "report.html")} target="_blank" rel="noreferrer">Open the full report</a>}
            </div>
          )}
        </>
      )}
    </div>
  );
}
