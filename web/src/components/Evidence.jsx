// Where a library model comes from: the kind of source, the first publication, and what the tests reproduce.
export default function Evidence({ info, title }) {
  if (!info) return <p className="hint">This model did not come from the library, so no source is recorded. Cite your own sources for the equations and parameter values.</p>;
  const first = info.primary;
  return (
    <div className="evidence">
      <h3>{title}</h3>
      <p><span className="chip on">{info.evidence_label}</span></p>
      <p><b>Equations taken from:</b> {info.followed}</p>
      <p><b>First published in:</b> {first ? (info.same ? "the same paper" : first) : "no single original paper exists"}
        {first && info.checked ? " (looked up and confirmed)" : first ? " (not yet looked up)" : ""}</p>
      <p><b>Checked against the paper:</b> {info.compared ? "yes, the equations were compared with it" : "not yet"}</p>
      {info.reproduced.length > 0 && <div><b>Published results the tests reproduce:</b><ul>{info.reproduced.map((r) => <li key={r}>{r}</li>)}</ul></div>}
      {info.notes && <p className="hint">{info.notes}</p>}
      <p className="hint">This describes the library model you loaded. If you have edited it since, your version differs. The parameter values in the library are only illustrative, unless a note says they come from a published table.</p>
    </div>
  );
}
