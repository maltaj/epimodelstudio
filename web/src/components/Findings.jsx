import { useState } from "react";
import { api } from "../api.js";
import { useGlossary } from "../hooks.js";

const CLASS = { DERIVED: "proved", "CHECKED NUMERICALLY": "numeric", "NOT DECIDED": "undecided" };

/** The trust label is always written out in words (colour is only a second cue). */
export function Badge({ label, tip }) {
  return <span className={"badge " + (CLASS[label] || "")} title={tip}>{label}</span>;
}

/** The plain-language findings. All text is data from the server: it is rendered as text, never as HTML. */
export function Findings({ results, onTerm }) {
  const p = results.plain;
  const { byId } = useGlossary();
  const TIPS = { DERIVED: "Derived by algebra or a named theorem whose conditions were checked.", "CHECKED NUMERICALLY": "Computed at your parameter values. Evidence, not a proof.", "NOT DECIDED": "The tool could not decide this." };
  const chips = (ids) => (ids || []).filter((i) => byId[i]).map((i) => <button key={i} className="chip" onClick={() => onTerm && onTerm(i)}>What is {byId[i].term.replace(/ \(.*\)$/, "")}?</button>);
  return (
    <div className="findings">
      <div className="headline">
        <p>{p.headline}</p>
        <Badge label={p.headline_label} />
      </div>
      <table>
        <thead><tr><th>Finding</th><th>How sure <button className="chip" onClick={() => onTerm && onTerm("trust_labels")} aria-label="What do the labels mean?">?</button></th></tr></thead>
        <tbody>
          {p.points.map((pt) => (
            <tr key={pt.key + pt.text}>
              <td>{pt.text}<div className="chips">{chips(pt.terms)}</div></td>
              <td><Badge label={pt.label} tip={TIPS[pt.label]} /><div className="basis">{pt.basis}</div></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="trust">{p.trust}</p>
      {p.cautions.length > 0 && (<><h4>Read with care</h4><ul>{p.cautions.map((c, i) => <li key={i}>{c}</li>)}</ul></>)}
    </div>
  );
}

const FILE_NAMES = {
  "report.html": "Report (all views)", "report.pdf": "Report (PDF)", "report.md": "Report (Markdown)", "report.tex": "LaTeX source",
  "latex_bundle.zip": "LaTeX bundle", "model.json": "Model file", "run_record.json": "Reproducibility record", "results.json": "Results (data)",
  "how_to_cite.txt": "How to cite (text, BibTeX, methods)",
  "fit_record.json": "Fit record (the data are inside)", "model_before_fit.json": "Model before the fit",
};

const BUNDLE = "reproducibility_bundle.zip";

/** Citation, BibTeX and the methods paragraph, each with a copy button. The text comes from the server and is shown as text. */
function CiteBox({ cite }) {
  const [note, setNote] = useState("");
  const copy = async (what, text) => {
    try { await navigator.clipboard.writeText(text); setNote(`Copied the ${what}.`); }
    catch { setNote("Your browser did not allow copying. Select the text and copy it yourself."); }
  };
  return (
    <section className="citebox" aria-label="How to cite this analysis">
      <h4>How to cite</h4>
      <p>{cite.citation}</p>
      <div className="row">
        <button onClick={() => copy("citation", cite.citation)}>Copy citation</button>
        <button onClick={() => copy("BibTeX entry", cite.bibtex)}>Copy BibTeX</button>
        <button onClick={() => copy("methods paragraph", cite.methods)}>Copy methods paragraph</button>
      </div>
      <details><summary>Show the methods paragraph</summary><p>{cite.methods}</p></details>
      <p className="hint" role="status">{note}</p>
    </section>
  );
}

export function Files({ id, files, cite, urlOf = api.fileUrl }) {
  const docs = files.filter((f) => FILE_NAMES[f] && f !== BUNDLE);
  const pics = files.filter((f) => f.endsWith(".png"));
  return (
    <div className="files">
      {files.includes(BUNDLE) && (
        <section className="bundlebox">
          <h4>Reproducibility bundle</h4>
          <p>One download with the model, the settings, the results, the report and a checksum list. A colleague or reviewer can repeat the analysis from it.</p>
          <a className="btn" href={urlOf(id, BUNDLE)} download={BUNDLE}>Download the bundle</a>
        </section>
      )}
      {cite && <CiteBox cite={cite} />}
      <ul>{docs.map((f) => <li key={f}><a href={urlOf(id, f)} target="_blank" rel="noreferrer" download={f === "report.html" ? undefined : f}>{FILE_NAMES[f]}</a> <span className="hint">{f}</span></li>)}</ul>
      <div className="pics">{pics.map((f) => <a key={f} href={urlOf(id, f)} target="_blank" rel="noreferrer"><img alt={f.replace(".png", "")} src={urlOf(id, f)} /></a>)}</div>
    </div>
  );
}

function queueText(q) {
  if (!q) return "Other analyses are running.";
  const r = q.running === 1 ? "1 analysis is running" : `${q.running} analyses are running`;
  return q.ahead ? `${r} (the server runs ${q.slots} at a time) and ${q.ahead} more ${q.ahead === 1 ? "is" : "are"} waiting ahead of yours.` : `${r} (the server runs ${q.slots} at a time).`;
}

export default function Results({ run, onCancel, tab, setTab, onTerm }) {
  if (run.phase === "idle") return null;
  const secs = run.started ? Math.round((Date.now() - run.started) / 1000) : 0;
  if (run.phase === "failed") {
    return <div className="results"><div className="note bad" role="alert"><b>The analysis did not finish.</b> {run.error}</div></div>;
  }
  if (run.phase !== "done") {
    const queued = run.phase === "queued";
    const msg = run.phase === "running"
      ? `Analysing… ${secs}s. The first run on a machine is slowest (the maths libraries load); a simple model usually takes seconds, a big one a minute or more.`
      : queued ? `Waiting for a free slot… ${secs}s. ${queueText(run.job && run.job.queue)} Yours starts when one finishes. If nothing of yours is running, restart the server to clear stuck analyses.`
      : `Sending the model to the server… ${secs}s`;
    return (
      <div className="results">
        <div className="note" role="status">{msg} <button onClick={onCancel}>Cancel</button></div>
      </div>
    );
  }
  const r = run.job.results;
  return (
    <div className="results">
      <div className="tabs" role="tablist">
        {[["findings", "Findings"], ["report", "Full report"], ["files", "Files"]].map(([k, t]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{t}</button>
        ))}
        <span className="grow" />
        <span className="hint">{r.verification.passed} of {r.verification.total} automatic cross-checks passed{secs ? ` · ${secs}s` : ""}</span>
      </div>
      {tab === "findings" && <Findings results={r} onTerm={onTerm} />}
      {tab === "report" && <iframe title="Full report" className="report" sandbox="allow-scripts" src={api.fileUrl(run.id, "report.html")} />}
      {tab === "files" && <Files id={run.id} files={run.job.files} cite={r.cite} />}
    </div>
  );
}
