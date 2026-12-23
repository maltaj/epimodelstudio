import { useEffect, useState } from "react";
import NumberInput from "./NumberInput.jsx";
import * as O from "../model/ops.js";
import { suggestBounds } from "../fitting.js";

/** A text field that commits on Enter or when you leave it, so half-typed names never reach the model. */
function CommitText({ value, onCommit, label, mono, ...rest }) {
  const [t, setT] = useState(value);
  useEffect(() => setT(value), [value]);
  const done = () => { if (t !== value) onCommit(t); };
  return <input {...rest} aria-label={label} className={mono ? "mono" : ""} value={t} onChange={(e) => setT(e.target.value)}
    onBlur={done} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") setT(value); }} />;
}

const OUTSIDE = "__outside__";
const NEW = "__new__";

/** "Add a flow" for the selected compartment: out of it to somewhere, or into it from somewhere. Choosing creates the flow at once and selects it so its rate can be typed. */
function AddFlow({ model, name, dispatch, onSelect }) {
  const others = model.compartments.filter((c) => c !== name);
  const choose = (dir, v) => {
    if (!v) return;
    if (v === NEW) dispatch({ type: "addFlowNew", anchor: name, dir });
    else {
      const other = v === OUTSIDE ? null : v;
      dispatch({ type: "addFlow", src: dir === "out" ? name : other, dst: dir === "out" ? other : name });
    }
    onSelect({ kind: "edge", index: model.flows.length });
  };
  return (
    <div className="addflow">
      <h4>Add a flow</h4>
      <label>Out of {name}, to
        <select aria-label={`Add a flow out of ${name}`} value="" onChange={(e) => choose("out", e.target.value)}>
          <option value="">Choose where it goes…</option>
          {others.map((c) => <option key={c} value={c}>{c}</option>)}
          <option value={OUTSIDE}>Outside the model (death, emigration)</option>
          <option value={NEW}>A new compartment…</option>
        </select>
      </label>
      <label>Into {name}, from
        <select aria-label={`Add a flow into ${name}`} value="" onChange={(e) => choose("in", e.target.value)}>
          <option value="">Choose where it comes from…</option>
          {others.map((c) => <option key={c} value={c}>{c}</option>)}
          <option value={OUTSIDE}>Outside the model (births, immigration)</option>
          <option value={NEW}>A new compartment…</option>
        </select>
      </label>
      <p className="hint">Each flow comes with a rate you can edit straight away. You can also drag from a small dot on this box to another box.</p>
    </div>
  );
}

export function SelectionPanel({ model, selection, dispatch, onSelect }) {
  if (!selection) {
    return (
      <div className="panel">
        <p className="hint"><b>Draw your model.</b> To add a flow, drag from one of the small dots on a box to another box, or click a box and use Add a flow. Double-click empty space to add a compartment. Click a box or an arrow to edit it; click a box to add births, deaths or migration (flows from or to outside the model).</p>
        <button onClick={() => dispatch({ type: "addCompartment" })}>+ Add compartment</button>
      </div>
    );
  }
  if (selection.kind === "node") {
    const name = selection.id;
    if (!model.compartments.includes(name)) return null;
    return (
      <div className="panel">
        <h3>Compartment</h3>
        <label>Name <CommitText label="Compartment name" value={name} onCommit={(to) => { dispatch({ type: "renameCompartment", from: name, to }); onSelect({ kind: "node", id: O.validName(to) && !model.compartments.includes(to) ? to : name }); }} /></label>
        <label className="check"><input type="checkbox" checked={model.infected.includes(name)} onChange={(e) => dispatch({ type: "setInfected", name, on: e.target.checked })} /> Infected compartment (carries the infection; used for R0)</label>
        <label>Initial value <NumberInput label={`Initial value of ${name}`} min={0} value={model.init[name] ?? 0} onCommit={(v) => dispatch({ type: "setInit", name, value: v })} /></label>
        <AddFlow model={model} name={name} dispatch={dispatch} onSelect={onSelect} />
        <button className="danger" onClick={() => { dispatch({ type: "removeCompartment", name }); onSelect(null); }}>Delete compartment and its flows</button>
      </div>
    );
  }
  const f = model.flows[selection.index];
  if (!f) return null;
  const end = (x) => (x === null ? "outside" : x);
  return (
    <div className="panel">
      <h3>Flow: {end(f.src)} → {end(f.dst)}</h3>
      <label>Rate (amount moving per unit time)
        <CommitText mono label="Flow rate" value={f.rate} onCommit={(rate) => dispatch({ type: "updateFlow", index: selection.index, patch: { rate } })} />
      </label>
      <p className="hint">Use <code>*</code> for products and <code>**</code> for powers, e.g. <code>beta*S*I/N</code>. <code>N</code> is the total population. Functions: exp, log, sqrt, min, max.</p>
      <label className="check"><input type="checkbox" checked={!!f.infection} onChange={(e) => dispatch({ type: "updateFlow", index: selection.index, patch: { infection: e.target.checked } })} /> This flow is a new infection (dashed red arrow)</label>
      <label>Label on the diagram (optional) <CommitText label="Flow label" value={f.label || ""} onCommit={(label) => dispatch({ type: "updateFlow", index: selection.index, patch: { label } })} /></label>
      <button className="danger" onClick={() => { dispatch({ type: "removeFlow", index: selection.index }); onSelect(null); }}>Delete flow</button>
    </div>
  );
}

/** The "fit this" tick of one parameter, shown once a data file has been read: ticking it offers bounds a factor of 10 each way and the current value as the start. */
function FitTick({ name, value, fitCtx }) {
  const t = fitCtx.ticks[name];
  return (
    <div className="pfield pwide fittick">
      <label className="check"><input type="checkbox" aria-label={`Fit ${name} to the data`} checked={!!t} onChange={(e) => fitCtx.setTick(name, e.target.checked ? suggestBounds(value) : null)} /> Fit this to the data</label>
      {t && <span className="bounds">{["min", "max", "start"].map((k) => <label key={k}><span className="cap">{k}</span><NumberInput label={`${k} of ${name} for the fit`} min={0} value={t[k]} onCommit={(x) => fitCtx.setTick(name, { [k]: x })} /></label>)}</span>}
    </div>
  );
}

export function ParametersPanel({ model, dispatch, fitCtx = null }) {
  const names = Object.keys(model.parameters);
  const timeUnit = model.time_unit && model.time_unit !== "unspecified" ? model.time_unit : "time";
  const missing = O.missingParameters(model);
  return (
    <div className="panel">
      {missing.length > 0 && (
        <div className="note warn">Used in a rate but not defined: <b>{missing.join(", ")}</b>{" "}
          <button onClick={() => dispatch({ type: "addMissingParameters" })}>Add them</button></div>
      )}
      <div className="plist">
        {names.map((n) => {
          const v = O.paramView(model.parameters[n]);
          const set = (patch) => dispatch({ type: "setParameter", name: n, view: { ...v, ...patch } });
          return (
            <div className="pcard" key={n}>
              <div className="pfield"><span className="cap">Name</span>
                <CommitText mono label={`Name of ${n}`} value={n} onCommit={(to) => dispatch({ type: "renameParameter", from: n, to })} /></div>
              <div className="pfield"><span className="cap">{v.mode === "value" ? "Value" : "Duration"}</span>
                {v.mode === "value"
                  ? <NumberInput label={`Value of ${n}`} min={0} value={v.value} onCommit={(x) => set({ value: x })} />
                  : <span className="dur"><NumberInput label={`Duration of ${n}`} min={0} value={v.duration} onCommit={(x) => set({ duration: x })} />
                      <select aria-label={`Duration unit of ${n}`} value={v.durationUnit} onChange={(e) => set({ durationUnit: e.target.value })}>
                        <option value="">{timeUnit}s</option>{O.TIME_UNITS.filter((u) => u !== "unspecified").map((u) => <option key={u} value={u}>{u}s</option>)}
                      </select></span>}</div>
              <button className="icon pdel" aria-label={`Delete ${n}`} title="Delete parameter" onClick={() => dispatch({ type: "removeParameter", name: n })}>×</button>
              <div className="pfield"><span className="cap">Entered as</span>
                <select aria-label={`Entry mode of ${n}`} value={v.mode} onChange={(e) => set({ mode: e.target.value })}>
                  <option value="value">rate</option><option value="duration">duration</option>
                </select></div>
              <div className="pfield"><span className="cap">Unit</span>
                {v.mode === "value" ? <input aria-label={`Unit of ${n}`} className="mono" placeholder={`1/${timeUnit}`} value={v.unit} onChange={(e) => set({ unit: e.target.value })} /> : <span className="hint">converted to a rate</span>}</div>
              <span />
              <div className="pfield pwide"><span className="cap">Meaning</span>
                <textarea aria-label={`Meaning of ${n}`} rows={2} maxLength={120} placeholder="e.g. transmission rate" value={v.label} onChange={(e) => set({ label: e.target.value.replace(/\n/g, " ") })} /></div>
              {fitCtx && v.mode === "value" && <FitTick name={n} value={v.value} fitCtx={fitCtx} />}
            </div>
          );
        })}
      </div>
      <button onClick={() => dispatch({ type: "addParameter" })}>+ Add parameter</button>
      <p className="hint">Units are optional. If you declare a time unit and give every parameter a unit, the tool checks that every flow adds up (people per time). A duration such as "5 days" is converted to a rate.</p>
    </div>
  );
}

export function SetupPanel({ model, dispatch }) {
  return (
    <div className="panel">
      <label>Model name <CommitText label="Model name" value={model.name} onCommit={(name) => dispatch({ type: "setName", name })} maxLength={200} /></label>
      <label>Time unit
        <select aria-label="Time unit" value={model.time_unit || "unspecified"} onChange={(e) => dispatch({ type: "setField", field: "time_unit", value: e.target.value })}>
          {O.TIME_UNITS.map((u) => <option key={u} value={u}>{u === "unspecified" ? "not declared" : u}</option>)}
        </select>
      </label>
      <label>Population is measured as
        <select aria-label="Population unit" value={model.population_unit || "unspecified"} onChange={(e) => dispatch({ type: "setField", field: "population_unit", value: e.target.value })}>
          {O.POP_UNITS.map((u) => <option key={u} value={u}>{u === "unspecified" ? "not declared" : u}</option>)}
        </select>
      </label>
      <label>Simulate until time <NumberInput label="End time" min={0} value={model.t_end} onCommit={(v) => dispatch({ type: "setField", field: "t_end", value: v })} /></label>
      <h4>Initial values</h4>
      <div className="inits">
        {model.compartments.map((c) => (
          <label key={c}>{c} <NumberInput label={`Initial value of ${c}`} min={0} value={model.init[c] ?? 0} onCommit={(v) => dispatch({ type: "setInit", name: c, value: v })} /></label>
        ))}
      </div>
    </div>
  );
}

export function ChecksPanel({ model, validation, dispatch }) {
  const unused = O.unusedParameters(model);
  const err = validation.status === "error" ? validation.error || "" : "";
  const noInfected = /No infected compartments/i.test(err) && model.compartments.length > 0;
  const likely = model.compartments.find((c) => /^i/i.test(c));           // a compartment named I, Is, Ih ... is the usual choice
  const noInfection = /No flow is marked as a new infection/i.test(err);
  const allZero = /All initial values are zero/i.test(err) && model.compartments.length > 0;
  const unknown = (err.match(/Unknown name '([^']+)'/) || [])[1];
  return (
    <div className="panel">
      {validation.status === "checking" && <div className="note">Checking the model…</div>}
      {validation.status === "offline" && <div className="note bad">{validation.error}</div>}
      {validation.status === "error" && (
        <div className="note bad" role="alert"><b>This model cannot be analysed yet.</b><br />{validation.error}
          {noInfected && dispatch && (
            <div className="fixes"><span>Which compartment carries the disease?</span>
              {model.compartments.map((c) => <button key={c} className={c === likely ? "suggest" : ""} onClick={() => dispatch({ type: "setInfected", name: c, on: true })}>Mark {c} as infected</button>)}
            </div>)}
          {noInfection && dispatch && (
            <div className="fixes"><span>Which flow is the transmission?</span>
              {model.flows.map((f, i) => f.src && f.dst && <button key={i} onClick={() => dispatch({ type: "updateFlow", index: i, patch: { infection: true } })}>Mark {f.src} → {f.dst} as new infection</button>)}
            </div>)}
          {allZero && dispatch && (
            <div className="fixes"><span>Where does the population start?</span>
              {model.compartments.map((c) => <button key={c} onClick={() => dispatch({ type: "setInit", name: c, value: 1 })}>Start with 1 in {c}</button>)}
            </div>)}
          {unknown && dispatch && (
            <div className="fixes"><button className="suggest" onClick={() => dispatch({ type: "addMissingParameters" })}>Add parameter {unknown}</button>
              <span>(you can set its value and unit under Parameters)</span></div>)}
        </div>)}
      {validation.status === "ok" && <div className="note ok">The model is valid ({validation.summary.compartments.length} compartments, {validation.summary.flows} flows).</div>}
      {validation.warnings.length > 0 && (<><h4>Warnings</h4><ul className="warnings">{validation.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></>)}
      {unused.length > 0 && <p className="hint">Parameters not used by any rate: {unused.join(", ")}.</p>}
    </div>
  );
}
