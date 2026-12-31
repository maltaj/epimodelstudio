import { useState } from "react";
import { api } from "../api.js";
import { Files } from "./Findings.jsx";
import { checkSummary, estimateRows, identSummary, r0Text, rateLines, stoppedStages } from "../fitting.js";

const Term = ({ id, onTerm, children }) => <>{children}{onTerm && id && <> <button className="chip" onClick={() => onTerm(id)} aria-label={`What does ${id.replace("_", " ")} mean?`}>?</button></>}</>;

/** The result of a fit, read from the saved fit record (so it is there after a reload). The figure, the full report and the downloads exist only while the server still holds the fit. */
export default function FitResults({ record, stale, run, onRebuild, onTerm }) {
  const [tab, setTab] = useState("fit");
  if (!record) return null;
  const live = run && run.phase === "done" && run.id && run.job ? run : null;
  const urlOf = api.fitFileUrl;
  const rows = estimateRows(record);
  const ident = identSummary(record);
  const checks = checkSummary(record);
  const stopped = stoppedStages(record);
  const r0 = r0Text(record);
  const ok = record.label === "ESTIMATED";
  const tabs = [["fit", "Fit"], ["ident", "Identifiability"], ...(live ? [["report", "Full report"], ["files", "Files"]] : [])];
  return (
    <div className="results fitresults">
      <div className="tabs" role="tablist">
        {tabs.map(([k, t]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{t}</button>)}
        <span className="grow" />
        <span className="hint">{checks.passed} of {checks.total} fit cross-checks passed</span>
      </div>
      {stale && <div className="note warn" role="status"><b>This fit belongs to an earlier version of the model.</b> The model has changed since, so its numbers are not shown. Fit again to get new ones.</div>}
      {!stale && tab === "fit" && (
        <div className="fitbody">
          <p className={"fitlabel " + (ok ? "ok" : "bad")}><b><Term id="estimated" onTerm={onTerm}>{record.label}</Term>.</b> {ok ? record.statement : `Do not rely on these values. ${(record.label_reasons || []).join(" ")}`}</p>
          {stopped.length > 0 && <div className="note warn" role="status">Did not finish: {stopped.join("; ")}. Results that depend on it are missing or incomplete.</div>}
          <table className="fittable">
            <thead><tr><th>Quantity</th><th>Estimate</th><th><Term id="profile_interval" onTerm={onTerm}>Interval</Term></th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.key}><td>{r.name}</td><td>{r.estimate}{r.atBound ? " (at a bound)" : ""}</td><td className={r.open ? "open" : ""}>{r.interval}</td></tr>)}</tbody>
          </table>
          <p className="hint">{record.n_observations} observations. Log-likelihood {Number(record.loglik).toFixed(2)}. Intervals are approximate (profile likelihood, chi-square).</p>
          {rateLines(record).length > 0 && <details open><summary>Fitted rates per day</summary><ul>{rateLines(record).map((x, i) => <li key={i}>{x}</li>)}</ul></details>}
          {r0 && <p>{r0}</p>}
          {live && <a href={urlOf(live.id, "fit.png")} target="_blank" rel="noreferrer"><img className="fitfig" alt="Data, expected curve and band" src={urlOf(live.id, "fit.png")} /></a>}
          {!live && (
            <p className="hint">The figure, the full report and the downloads are kept by the server for a limited time.{" "}
              {onRebuild && !(run && ["submitting", "queued", "running"].includes(run.phase))
                ? <><button onClick={onRebuild}>Rebuild them from this saved fit</button> (the server checks the saved fit against the model and its data; nothing is fitted again.)</>
                : null}
              {run && run.phase === "failed" && run.error && <span className="bad"> {run.error}</span>}</p>
          )}
          <details><summary>What these numbers do not say</summary><ul>{(record.limitations || []).map((l, i) => <li key={i}>{l}</li>)}</ul></details>
          <details><summary>Cross-checks ({checks.passed} of {checks.total} passed)</summary>
            <ul>{(record.checks || []).map((c, i) => <li key={i} className={String(c.status).toLowerCase() === "pass" ? "" : "failed"}>{String(c.status).toLowerCase() === "pass" ? "\u2713" : "\u2717"} {c.name}{c.detail ? <span className="hint"> {c.detail}</span> : null}</li>)}</ul></details>
        </div>
      )}
      {!stale && tab === "ident" && (
        <div className="fitbody">
          {!ident && <p>The identifiability test was not run for this fit.</p>}
          {ident && (
            <>
              <p><b><Term>{ident.verdict}</Term>.</b> {ident.label} <Term id="identifiability" onTerm={onTerm}>What is identifiability?</Term></p>
              <p>{ident.statement}</p>
              {ident.stopped && <div className="note warn">The test did not finish ({ident.stopped}); its result is incomplete.</div>}
              {ident.confounded.length > 0 && <><p>These combinations of fitted quantities cannot be separated by these data (signed loadings):</p><ul>{ident.confounded.map((c, i) => <li key={i}>{c}</li>)}</ul></>}
              {ident.weakest && <p className="hint">Weakest direction: {ident.weakest.combo} (ratio {Number(ident.weakest.ratio).toPrecision(2)}). A clean result here does not mean narrow intervals: see the intervals on the Fit tab.</p>}
              {ident.notes.map((n, i) => <p className="hint" key={i}>{n}</p>)}
            </>
          )}
        </div>
      )}
      {live && tab === "report" && <iframe title="Full report of the fit" className="report" sandbox="allow-scripts" src={urlOf(live.id, "report.html")} />}
      {live && tab === "files" && <Files id={live.id} files={live.job.files || []} cite={null} urlOf={urlOf} />}
    </div>
  );
}
