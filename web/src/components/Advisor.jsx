import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useGlossary } from "../hooks.js";

/** Questionnaire advisor: plain questions -> two or three library models, each saying what matched and what to edit.
 *  All text comes from the server and is shown as text. `onUse(name)` loads the chosen template. */
export default function Advisor({ onUse, onClose }) {
  const [questions, setQuestions] = useState(null);
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [openTerm, setOpenTerm] = useState(null);
  const { byId } = useGlossary();
  const gen = useRef(0);

  useEffect(() => { api.advisorQuestions().then(setQuestions).catch((e) => setError(e.message)); }, []);
  useEffect(() => {
    const my = ++gen.current;                                    // ignore answers that arrive after a newer choice
    api.advise(answers).then((r) => { if (my === gen.current) { setResult(r); setError(null); } })
      .catch((e) => { if (my === gen.current) setError(e.message); });
  }, [answers]);
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const setOne = (id, v) => setAnswers((a) => { const n = { ...a }; if (n[id] === v) delete n[id]; else n[id] = v; return n; });
  const toggle = (id, v) => setAnswers((a) => {
    const cur = a[id] || [], next = cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v], n = { ...a };
    if (next.length) n[id] = next; else delete n[id];
    return n;
  });
  const terms = (ids) => (ids || []).filter((i) => byId[i]).map((i) => (
    <button key={i} className={"chip" + (openTerm === i ? " on" : "")} aria-expanded={openTerm === i} onClick={() => setOpenTerm(openTerm === i ? null : i)}>
      What is {byId[i].term.replace(/ \(.*\)$/, "")}?
    </button>));

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-label="Model advisor">
      <div className="advisor">
        <header>
          <h2>Which model should I start from?</h2>
          <button className="icon" aria-label="Close the advisor" onClick={onClose}>×</button>
        </header>
        <p className="hint">Answer what you know and skip the rest. Suggestions update as you answer. Click a question again to clear it.</p>
        {error && <div className="banner error" role="alert">{error}</div>}
        <div className="advisor-body">
          <div className="questions">
            {!questions && !error && <p className="hint">Loading…</p>}
            {(questions || []).map((q) => (
              <fieldset key={q.id}>
                <legend>{q.text}</legend>
                <div className="chips">{terms(q.terms)}</div>
                {q.options.map((o) => (
                  <label key={o.value}>
                    <input type={q.multi ? "checkbox" : "radio"} name={q.id}
                      checked={q.multi ? (answers[q.id] || []).includes(o.value) : answers[q.id] === o.value}
                      onChange={() => (q.multi ? toggle(q.id, o.value) : null)}
                      onClick={() => (q.multi ? null : setOne(q.id, o.value))} />
                    {o.label}
                  </label>
                ))}
              </fieldset>
            ))}
          </div>
          <div className="suggestions" aria-live="polite">
            {openTerm && byId[openTerm] && (
              <div className="definition">
                <b>{byId[openTerm].term}.</b> {byId[openTerm].short} <i>Example:</i> {byId[openTerm].example}
                <button className="icon" aria-label="Hide the definition" onClick={() => setOpenTerm(null)}>×</button>
              </div>
            )}
            {result && <p className="hint">{result.note}</p>}
            {result && result.suggestions.map((s, i) => (
              <article key={s.name} className="suggestion" data-name={s.name}>
                <h3>{i + 1}. {s.title}</h3>
                <p className="hint">Matches {s.matched} of your {s.asked} answers · {s.category_title} · {s.compartments.join(", ")} · Source: {s.source}{s.evidence ? ` (${s.evidence.evidence_label})` : ""}</p>
                {s.matches.length > 0 && <ul className="ok">{s.matches.map((t, k) => <li key={k}>{t}</li>)}</ul>}
                {s.differences.length > 0 && (<><b>You may want to change</b><ul className="diff">{s.differences.map((t, k) => <li key={k}>{t}</li>)}</ul></>)}
                <div className="chips">{terms(s.terms)}</div>
                <button className="primary" onClick={() => onUse(s.name)}>Use this model</button>
              </article>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
