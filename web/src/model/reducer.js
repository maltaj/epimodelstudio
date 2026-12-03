// The editor state: the model being edited plus an undo/redo history. Every edit is a pure function from ops.js.
import * as O from "./ops.js";

export const MAX_HISTORY = 100;

export function initialState(model = O.emptyModel()) {
  return { model, past: [], future: [], dirty: false, notice: null, loads: 0 };
}

function commit(state, model, notice = null) {
  if (model === state.model) return { ...state, notice };
  return { model, past: [...state.past, state.model].slice(-MAX_HISTORY), future: [], dirty: true, notice, loads: state.loads };
}

export function reducer(state, a) {
  switch (a.type) {
    case "load":
      return { ...initialState(a.model), notice: a.notice || null, loads: state.loads + 1 };      // loads: the canvas re-fits its view when it changes
    case "undo":
      return state.past.length ? { model: state.past.at(-1), past: state.past.slice(0, -1), future: [state.model, ...state.future], dirty: true, notice: null, loads: state.loads } : state;
    case "redo":
      return state.future.length ? { model: state.future[0], past: [...state.past, state.model], future: state.future.slice(1), dirty: true, notice: null, loads: state.loads } : state;
    case "saved":
      return { ...state, dirty: false, notice: a.notice || null };
    case "notify":                // show a message without touching the model, the undo history or the unsaved-changes flag
      return { ...state, notice: a.notice || null };
    case "dismissNotice":
      return { ...state, notice: null };
    case "setName":
      return commit(state, { ...state.model, name: a.name });
    case "setField": {            // t_end, time_unit, population_unit, sweep ...
      const m = { ...state.model, [a.field]: a.value };
      if (a.value === "" || a.value === "unspecified" || a.value === undefined) delete m[a.field];
      return commit(state, m);
    }
    case "addCompartment":
      return commit(state, O.addCompartment(state.model, a.pos).model);
    case "removeCompartment":
      return commit(state, O.removeCompartment(state.model, a.name));
    case "renameCompartment": {
      const r = O.renameCompartment(state.model, a.from, a.to);
      return commit(state, r.model, r.error ? { kind: "error", text: r.error } : null);
    }
    case "setInfected":
      return commit(state, O.setInfected(state.model, a.name, a.on));
    case "setInit":
      return commit(state, O.setInit(state.model, a.name, a.value));
    case "addFlow": {
      const r = O.addFlow(state.model, a.src, a.dst);
      return commit(state, r.model, r.error ? { kind: "error", text: r.error } : null);
    }
    case "addFlowNew": {
      const r = O.addFlowWithNew(state.model, a.anchor, a.dir);
      return commit(state, r.model, r.error ? { kind: "error", text: r.error } : null);
    }
    case "updateFlow":
      return commit(state, O.updateFlow(state.model, a.index, a.patch));
    case "removeFlow":
      return commit(state, O.removeFlow(state.model, a.index));
    case "setParameter":
      return commit(state, O.setParameter(state.model, a.name, a.view));
    case "addParameter":
      return commit(state, O.addParameter(state.model));
    case "removeParameter":
      return commit(state, O.removeParameter(state.model, a.name));
    case "renameParameter": {
      const r = O.renameParameter(state.model, a.from, a.to);
      return commit(state, r.model, r.error ? { kind: "error", text: r.error } : null);
    }
    case "addMissingParameters":
      return commit(state, O.addMissingParameters(state.model));
    case "movePositions": {       // after a drag: one undo step per drag, not one per mouse move
      const model = O.setPositions(state.model, a.nodes);
      return JSON.stringify(model.positions) === JSON.stringify(state.model.positions) ? state : commit(state, model);
    }
    default:
      return state;
  }
}
