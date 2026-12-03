import { clearShift, samplePath } from "../labelspace.js";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ReactFlow, Background, Controls, Handle, Position, ConnectionMode, EdgeLabelRenderer, BaseEdge, getBezierPath,
  applyNodeChanges, ReactFlowProvider, useReactFlow, MarkerType,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { isOutside, toGraph } from "../model/ops.js";

const SIDES = [Position.Top, Position.Right, Position.Bottom, Position.Left];

function CompartmentNode({ data, selected }) {
  return (
    <div className={"cnode" + (data.infected ? " infected" : "") + (selected ? " selected" : "")} title={data.infected ? "Infected compartment" : "Compartment"}>
      {SIDES.map((p) => <Handle key={p} id={p} type="source" position={p} className="handle" />)}
      <span className="cname">{data.name}</span>
      {data.infected && <span className="ctag">infected</span>}
    </div>
  );
}

function OutsideNode() {
  return (
    <div className="onode" title="Outside the model (births, deaths, migration)">
      {SIDES.map((p) => <Handle key={p} id={p} type="source" position={p} className="handle" />)}
    </div>
  );
}

const PERP = 24;      // pixels between parallel arrows

/** Current canvas zoom, read from the viewport element the labels sit in. */
function viewZoom(el) {
  const vp = el.closest(".react-flow__viewport");
  const m = vp && /scale\(([\d.]+)\)/.exec(vp.style.transform || "");
  return m ? parseFloat(m[1]) : 1;
}

function FlowEdge({ id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data, selected, markerEnd }) {
  // spread parallel arrows sideways, on the same side whichever way each one points
  const dx = targetX - sourceX, dy = targetY - sourceY, len = Math.hypot(dx, dy) || 1;
  const sgn = data.reversed ? -1 : 1;
  // long arrows (an infection, or immunity returning to the start of the chain) pass behind other boxes: arc them over the top (ends stay on their boxes)
  const arc = len > 200 ? Math.min(90, len * 0.25) * (1 + 0.5 * (data.index % 2)) : 0;
  const off = arc ? 0 : (data.parallel - (data.count - 1) / 2) * PERP * sgn;
  const ox = (-dy / len) * off, oy = (dx / len) * off;
  let path, mx, my;
  if (arc) {
    const up = dx >= 0 ? 1 : -1;                                                  // the same side (above) whichever way the arrow points
    const cx = (sourceX + targetX) / 2 + up * (dy / len) * arc * 2, cy = (sourceY + targetY) / 2 - up * (dx / len) * arc * 2;   // control point on the upper side
    path = `M ${sourceX},${sourceY} Q ${cx},${cy} ${targetX},${targetY}`;
    mx = 0.25 * sourceX + 0.5 * cx + 0.25 * targetX; my = 0.25 * sourceY + 0.5 * cy + 0.25 * targetY;
  } else {
    [path, mx, my] = getBezierPath({ sourceX: sourceX + ox, sourceY: sourceY + oy, targetX: targetX + ox, targetY: targetY + oy, sourcePosition, targetPosition });
  }
  // stagger default label positions along long arrows so labels of neighbouring arrows do not sit on each other
  const along = !arc && len > 220 ? ((data.index % 3) - 1) * Math.min(0.2 * len, 70) : 0;
  const [mox, moy] = data.labelOffset || [0, 0];
  const [aox, aoy] = data.autoOffset || [0, 0];       // small nudge that keeps neighbouring labels apart (set by the canvas, not by the user)
  // a label wider than its arrow would cover the boxes at either end: lift it off the line, alternating sides
  const shown0 = data.label || data.rate;
  const wide = !arc && Math.min(shown0.length, 24) * 7.3 + 14 > len - 24;
  const lift = wide ? (data.index % 2 ? 1 : -1) * (20 + 12 * (Math.floor(data.index / 2) % 3)) : 0;
  const lx = mx + (dx / len) * along + (-dy / len) * lift + mox + aox;
  const ly = my + (dy / len) * along + (dx / len) * lift + moy + aoy;
  const text = data.label || data.rate;
  const [hover, setHover] = useState(false);
  const full = hover || selected;
  const drag = useRef(null);
  const down = (e) => {
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { x: e.clientX, y: e.clientY, o: [mox, moy], moved: false };
    data.onSelect && data.onSelect();
  };
  const move = (e) => {
    const d = drag.current; if (!d) return;
    const z = viewZoom(e.currentTarget), ddx = (e.clientX - d.x) / z, ddy = (e.clientY - d.y) / z;
    if (Math.abs(ddx) + Math.abs(ddy) > 2) d.moved = true;
    data.onLabelMove && data.onLabelMove(data.index, [d.o[0] + ddx, d.o[1] + ddy]);
  };
  const up = () => { drag.current = null; };
  return (
    <>
      <BaseEdge id={id} path={path} markerEnd={markerEnd} interactionWidth={22}
        style={{ stroke: data.infection ? "#c33" : "#334", strokeWidth: selected ? 3 : 1.8, strokeDasharray: data.infection ? "6 4" : undefined }} />
      <EdgeLabelRenderer>
        <div className={"elabel nodrag nopan" + (selected ? " selected" : "") + (data.infection ? " inf" : "") + (full ? " full" : "")}
          data-index={data.index} title="Drag to move this label (double-click to put it back)"
          onMouseDown={(e) => e.stopPropagation()} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
          onDoubleClick={(e) => { e.stopPropagation(); data.onLabelMove && data.onLabelMove(data.index, null); }}
          onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
          style={{ transform: `translate(-50%, -50%) translate(${lx}px, ${ly}px)` }}>
          {full || text.length <= 24 ? text : text.slice(0, 23) + "…"}
        </div>
      </EdgeLabelRenderer>
    </>
  );
}

const nodeTypes = { compartment: CompartmentNode, outside: OutsideNode };
const edgeTypes = { flow: FlowEdge };

/** Leave each box from the side that faces the other end. */
function sides(a, b) {
  const dx = b.x - a.x, dy = b.y - a.y;
  return Math.abs(dx) >= Math.abs(dy) * 0.8
    ? (dx >= 0 ? [Position.Right, Position.Left] : [Position.Left, Position.Right])
    : (dy >= 0 ? [Position.Bottom, Position.Top] : [Position.Top, Position.Bottom]);
}

function Inner({ model, selection, onSelect, dispatch, fitKey, layoutRef, startLayout }) {
  const graph = useMemo(() => toGraph(model), [model]);
  const [nodes, setNodes] = useState(graph.nodes);
  const moved = useRef({});
  const { screenToFlowPosition, fitView } = useReactFlow();
  const [labelOff, setLabelOff] = useState({});      // where the user dragged each rate label (view only, per flow)
  const nFlows = model.flows.length;
  const firstRun = useRef(true);
  useEffect(() => {
    const loaded = fitKey !== lastFit.current || firstRun.current; lastFit.current = fitKey; firstRun.current = false;      // the first run is the page opening: apply the layout kept with the draft
    setLabelOff(loaded && startRef.current ? { ...startRef.current.labels } : {});
  }, [nFlows, fitKey]);
  const [autoOff, setAutoOff] = useState({});       // automatic nudges that separate overlapping labels
  const wrap = useRef(null);
  const manual = useRef(labelOff); manual.current = labelOff;
  const startRef = useRef(startLayout); startRef.current = startLayout;       // layout saved with a project, applied when that project is opened
  const lastFit = useRef(fitKey);
  const moveLabel = useCallback((i, o) => setLabelOff((m) => { const n = { ...m }; if (o) n[i] = o; else delete n[i]; return n; }), []);

  useEffect(() => {      // keep rate labels from sitting on top of each other: measure them on screen, then push apart the ones that overlap
    setAutoOff({});
    let alive = true, tries = 0, timer;
    const step = () => {
      if (!alive) return;
      const els = [...document.querySelectorAll(".react-flow .elabel")];
      const z = els.length ? viewZoom(els[0]) : 1;
      const rects = els.map((el) => ({ i: Number(el.dataset.index), r: el.getBoundingClientRect() }));
      const push = {};
      const addPush = (k, dx, dy) => { const o = push[k] || [0, 0]; push[k] = [o[0] + dx, o[1] + dy]; };
      for (let a = 0; a < rects.length; a++) for (let b = a + 1; b < rects.length; b++) {
        const A = rects[a].r, B = rects[b].r, pad = 6;
        const ox = Math.min(A.right, B.right) - Math.max(A.left, B.left) + pad, oy = Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top) + pad;
        if (ox <= 0 || oy <= 0) continue;
        const mover = manual.current[rects[b].i] ? rects[a].i : rects[b].i;           // never move a label the user placed
        if (manual.current[mover]) continue;
        const dir = ((mover === rects[b].i ? B.top + B.bottom : A.top + A.bottom) >= (mover === rects[b].i ? A.top + A.bottom : B.top + B.bottom)) ? 1 : -1;
        addPush(mover, 0, dir * (oy + 2) / z);
      }
      // a label may not sit on the line of another arrow either: move it up or down by the smallest amount that clears every other arrow
      const paths = [...document.querySelectorAll(".react-flow__edge")].map((g) => ({ id: g.getAttribute("data-id"), path: g.querySelector("path.react-flow__edge-path") })).filter((p) => p.path);
      if (paths.length > 1) {
        const samples = paths.map((p) => ({ i: Number(String(p.id).replace(/^f/, "")), pts: samplePath(p.path) }));
        for (const { i, r } of rects) {
          if (manual.current[i] || push[i]) continue;
          const others = samples.filter((s) => s.i !== i).flatMap((s) => s.pts);
          const sh = clearShift(r, others);
          if (sh && (sh[0] || sh[1])) addPush(i, sh[0] / z, sh[1] / z);
        }
      }
      const keys = Object.keys(push);
      if (!keys.length || ++tries > 12) return;
      setAutoOff((m) => { const n = { ...m }; keys.forEach((k) => { const o = n[k] || [0, 0]; n[k] = [o[0] + push[k][0], o[1] + push[k][1]]; }); return n; });
      timer = setTimeout(step, 60);
    };
    timer = setTimeout(step, 450);
    return () => { alive = false; clearTimeout(timer); };
  }, [graph, fitKey]);

  useEffect(() => {      // the model changed: take its layout, but keep marker nodes where the user dragged them
    setNodes(graph.nodes.map((n) => (isOutside(n.id) && moved.current[n.id] ? { ...n, position: moved.current[n.id] } : n)));
  }, [graph]);

  useEffect(() => {      // a model was loaded (template, import, new): show all of it
    const t = setTimeout(() => fitView({ padding: 0.25, maxZoom: 1.2, duration: 150 }), 60);
    moved.current = { ...(startRef.current?.markers || {}) };
    setNodes(graph.nodes.map((n) => (isOutside(n.id) && moved.current[n.id] ? { ...n, position: moved.current[n.id] } : n)));
    return () => clearTimeout(t);
  }, [fitKey, fitView]);

  useEffect(() => { if (layoutRef) layoutRef.current = { get: () => ({ labels: { ...manual.current }, markers: { ...moved.current } }) }; });
  const pos = Object.fromEntries(nodes.map((n) => [n.id, n.position]));
  const shownNodes = nodes.map((n) => ({ ...n, selected: selection?.kind === "node" && selection.id === n.id }));
  const shownEdges = graph.edges.map((e) => {
    const [sh, th] = pos[e.source] && pos[e.target] ? sides(pos[e.source], pos[e.target]) : [Position.Right, Position.Left];
    return { ...e, data: { ...e.data, labelOffset: labelOff[e.data.index], autoOffset: autoOff[e.data.index], onLabelMove: moveLabel, onSelect: () => onSelect({ kind: "edge", index: e.data.index }) }, sourceHandle: sh, targetHandle: th, selected: selection?.kind === "edge" && selection.index === e.data.index,
      markerEnd: { type: MarkerType.ArrowClosed, color: e.data.infection ? "#c33" : "#334" } };
  });

  const onNodesChange = useCallback((changes) => {
    setNodes((ns) => {
      const next = applyNodeChanges(changes.filter((c) => c.type === "position" || c.type === "dimensions"), ns);
      next.forEach((n) => { if (isOutside(n.id)) moved.current[n.id] = n.position; });
      return next;
    });
  }, []);

  const onConnect = useCallback((c) => {
    if (isOutside(c.source) || isOutside(c.target)) return;     // outside markers are added from the Edit panel
    dispatch({ type: "addFlow", src: c.source, dst: c.target });
    onSelect({ kind: "edge", index: model.flows.length });
  }, [dispatch, model.flows.length, onSelect]);

  return (
    <div className="canvas"
      onDoubleClick={(e) => {
        if (e.target.classList && e.target.classList.contains("react-flow__pane")) {
          const p = screenToFlowPosition({ x: e.clientX, y: e.clientY });
          dispatch({ type: "addCompartment", pos: [Math.round(p.x / 8) / 10, Math.round(-p.y / 8) / 10] });
        }
      }}>
      {model.compartments.length < 2 && (
        <div className="canvas-hint" role="note">
          {model.compartments.length === 0
            ? "Add a compartment (double-click the canvas or use the Edit tab), then connect two with an arrow. Afterwards mark which compartments carry the disease (click a box, tick “Infected compartment”)."
            : "Add a second compartment, then connect two with an arrow."}
        </div>
      )}
      <ReactFlow
        nodes={shownNodes} edges={shownEdges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
        onNodesChange={onNodesChange} onConnect={onConnect}
        onNodeDragStop={() => dispatch({ type: "movePositions", nodes })}
        onNodeClick={(_, n) => onSelect(isOutside(n.id) ? null : { kind: "node", id: n.id })}
        onEdgeClick={(_, e) => onSelect({ kind: "edge", index: e.data.index })}
        onPaneClick={() => onSelect(null)}
        onNodesDelete={(ns) => ns.filter((n) => !isOutside(n.id)).forEach((n) => dispatch({ type: "removeCompartment", name: n.id }))}
        onEdgesDelete={(es) => es.map((e) => e.data.index).sort((a, b) => b - a).forEach((i) => dispatch({ type: "removeFlow", index: i }))}
        connectionMode={ConnectionMode.Loose} deleteKeyCode={["Backspace", "Delete"]}
        zoomOnDoubleClick={false} fitView fitViewOptions={{ padding: 0.25, maxZoom: 1.2 }} minZoom={0.3} maxZoom={2}
        proOptions={{ hideAttribution: true }}>
        <Background gap={20} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}

export default function Canvas(props) {
  return <ReactFlowProvider><Inner {...props} /></ReactFlowProvider>;
}
