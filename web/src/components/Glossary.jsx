import { useEffect, useMemo, useRef, useState } from "react";
import { useGlossary } from "../hooks.js";

/** Plain-language definitions. All text comes from the server and is shown as text. `focus` opens one entry (and scrolls to it). */
export default function GlossaryPanel({ focus }) {
  const { list } = useGlossary();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(focus || null);
  const refs = useRef({});
  useEffect(() => { if (focus) { setOpen(focus); setQ(""); } }, [focus]);
  useEffect(() => { if (open && refs.current[open]) refs.current[open].scrollIntoView({ block: "nearest" }); }, [open, list.length]);
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return t ? list.filter((e) => (e.term + " " + e.short).toLowerCase().includes(t)) : list;
  }, [list, q]);
  return (
    <div className="glossary">
      <input type="search" aria-label="Search the glossary" placeholder="Search terms (for example R0)" value={q} onChange={(e) => setQ(e.target.value)} />
      {list.length === 0 && <p className="hint">Loading…</p>}
      {list.length > 0 && shown.length === 0 && <p className="hint">No term matches that.</p>}
      {shown.map((e) => (
        <section key={e.id} ref={(el) => { refs.current[e.id] = el; }} className={"term" + (open === e.id ? " open" : "")}>
          <h4><button aria-expanded={open === e.id} onClick={() => setOpen(open === e.id ? null : e.id)}>{e.term}</button></h4>
          <p>{e.short}</p>
          {open === e.id && (
            <div className="detail">
              <p><b>Example.</b> {e.example}</p>
              <p><b>Why it matters here.</b> {e.matters}</p>
              <p><b>Formally.</b> <code>{e.formal}</code></p>
              <p className="refs"><b>Source{e.refs.length > 1 ? "s" : ""}.</b> {e.refs.join("; ")}</p>
            </div>
          )}
        </section>
      ))}
    </div>
  );
}
