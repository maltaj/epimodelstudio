import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { diagnosticsText } from "../diagnostics.js";
import { listProjects } from "../projects.js";

/** Version of the program, and a text to send to whoever supports this program when something goes wrong. */
export default function About({ model, validation, run }) {
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState(null);
  const [copied, setCopied] = useState(null);
  useEffect(() => { api.health().then(setHealth).catch((e) => setHealthError(e.message)); }, []);
  const text = useMemo(() => diagnosticsText({
    health, healthError, model, validation, run, projectCount: listProjects().length,
    env: { href: window.location.href, userAgent: navigator.userAgent, width: window.innerWidth, height: window.innerHeight },
  }), [health, healthError, model, validation, run]);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setCopied("Copied. Paste it into your message."); }
    catch { setCopied("Your browser did not allow copying. Select the text below and copy it yourself."); }
  };
  return (
    <div className="panel about">
      <h3>Epidemic Model Studio</h3>
      <p className="hint">{health ? `Engine version ${health.engine_version}, model file format ${health.schema}.` : healthError ? "The analysis server cannot be reached." : "Checking the server\u2026"}</p>
      <h3>If something goes wrong</h3>
      <p className="hint">Copy the text below and send it to the person who gave you this program, with a sentence about what you did and what you expected. It contains your current model, so read it first.</p>
      <button onClick={copy}>Copy diagnostics</button>
      {copied && <div className="note" role="status">{copied}</div>}
      <textarea readOnly aria-label="Diagnostics text" rows={8} value={text} onFocus={(e) => e.target.select()} />
    </div>
  );
}
