import { useEffect, useState } from "react";
import { deleteProject, listProjects, renameProject } from "../projects.js";

const when = (iso) => { try { return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }); } catch { return ""; } };

/** The saved projects of this browser: save the model you are editing, open another, or delete one. All names are shown as text. */
export default function Projects({ modelName, currentId, onSave, onOpen, onExport, onImport, onRenamed, onClose }) {
  const [items, setItems] = useState(() => listProjects());
  const [name, setName] = useState(modelName);
  const [error, setError] = useState(null);
  const [renaming, setRenaming] = useState(null);       // {id, text} while a name is being edited
  const refresh = () => setItems(listProjects());
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const guard = (fn) => { try { fn(); setError(null); refresh(); } catch (e) { setError(e.message); } };
  const clean = name.trim();
  return (
    <div className="overlay" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="projects" role="dialog" aria-label="Saved projects">
        <header><h2>Saved projects</h2><button className="icon" aria-label="Close" onClick={onClose}>×</button></header>
        <p className="hint">Projects are saved in this browser on this computer, not on a server. To keep a copy or move one to another computer, export it as a file and import it there.</p>
        <div className="saverow"><button onClick={() => { onClose(); onImport(); }}>Import a file…</button></div>
        <div className="saverow">
          <label>Name <input aria-label="Project name" value={name} maxLength={200} onChange={(e) => setName(e.target.value)} /></label>
          {currentId && <button className="primary" disabled={!clean} onClick={() => guard(() => onSave(clean, currentId))}>Save</button>}
          <button className={currentId ? "" : "primary"} disabled={!clean} onClick={() => guard(() => onSave(clean, null))}>{currentId ? "Save as new" : "Save"}</button>
        </div>
        {error && <div className="note warn" role="alert">{error}</div>}
        {items.length === 0 ? <p className="hint">Nothing saved yet.</p> : (
          <ul className="plistbox">
            {items.map((p) => (
              <li key={p.id} className={p.id === currentId ? "cur" : ""}>
                {renaming && renaming.id === p.id ? (
                  <span className="pname">
                    <input autoFocus aria-label={`New name for ${p.name}`} value={renaming.text} maxLength={200}
                      onChange={(e) => setRenaming({ id: p.id, text: e.target.value })}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") { guard(() => { renameProject(p.id, renaming.text); setRenaming(null); onRenamed && onRenamed(p.id, renaming.text.trim()); }); }
                        if (e.key === "Escape") { e.stopPropagation(); setRenaming(null); }
                      }} />
                  </span>
                ) : (
                  <span className="pname"><b>{p.name}</b>{p.id === currentId ? " (open now)" : ""}<br /><span className="hint">{p.compartments} compartments, saved {when(p.saved_at)}</span></span>
                )}
                <button onClick={() => onOpen(p.id)}>Open</button>
                {renaming && renaming.id === p.id
                  ? <button aria-label={`Done renaming ${p.name}`} onClick={() => guard(() => { renameProject(p.id, renaming.text); setRenaming(null); onRenamed && onRenamed(p.id, renaming.text.trim()); })}>Done</button>
                  : <button aria-label={`Rename ${p.name}`} onClick={() => setRenaming({ id: p.id, text: p.name })}>Rename</button>}
                <button aria-label={`Export ${p.name}`} onClick={() => onExport(p.id)}>Export</button>
                <button aria-label={`Delete ${p.name}`} onClick={() => { if (window.confirm(`Delete the saved project "${p.name}"? This cannot be undone.`)) guard(() => { deleteProject(p.id); }); }}>Delete</button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
