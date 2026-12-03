"""Draggable layout editor for the compartment diagram: one self-contained HTML file.

Drag compartments, the arrows follow; "Copy layout" gives JSON that `apply_layout` (or the report) uses, so the final
PDF/HTML diagram has exactly the arrangement the researcher chose. This is the same interaction the React canvas will
offer; the layout JSON is the contract between them.
"""
import json
from .diagram import W, H, GAP, connections


def default_positions(model):
    return model.positions or {c: (i * (W + GAP), 0.0) for i, c in enumerate(model.compartments)}


def apply_layout(model, layout):
    """layout: dict {compartment: [x, y]} or a JSON string/file path. Unknown names are an error; missing ones keep defaults."""
    if isinstance(layout, str):
        layout = json.load(open(layout, encoding="utf-8")) if not layout.lstrip().startswith("{") else json.loads(layout)
    bad = set(layout) - set(model.compartments)
    if bad: raise ValueError(f"Unknown compartments in layout: {sorted(bad)}")
    pos = dict(default_positions(model))
    pos.update({k: (float(v[0]), float(v[1])) for k, v in layout.items()})
    model.positions = pos
    return pos


def export_editor(model, path):
    pos = default_positions(model)
    data = dict(
        name=model.name, W=W, H=H, infected=model.infected, compartments=model.compartments,
        pos={c: list(map(float, pos[c])) for c in model.compartments},
        flows=[dict(src=f.src, dst=f.dst, rate=f.rate, infection=f.infection) for f in model.flows],
        links=[dict(a=a, b=b, kind=k) for a, b, k in sorted(connections(model)) if k != "flow"],
    )
    html = TEMPLATE.replace("/*DATA*/", json.dumps(data))
    open(path, "w", encoding="utf-8").write(html)
    return path


TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Layout editor</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#fafafa}
header{padding:10px 16px;background:#fff;border-bottom:1px solid #ddd;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
h1{font-size:16px;margin:0 12px 0 0} button{padding:6px 12px;border:1px solid #888;background:#fff;border-radius:6px;cursor:pointer}
button:hover{background:#eef} svg{width:100%;height:calc(100vh - 120px);touch-action:none;background:#fff}
svg text{user-select:none;-webkit-user-select:none}.box{cursor:grab} .box:active{cursor:grabbing} #out{font:12px monospace;padding:6px 16px;white-space:pre-wrap;color:#333}
.hint{color:#555;font-size:13px}
</style></head><body>
<header><h1 id="t"></h1><button id="reset">Reset layout</button><button id="copy">Copy layout</button>
<button id="dl">Download layout.json</button><span class="hint">Drag the boxes; arrows follow. Then use the layout in the report (<code>apply_layout(model, "layout.json")</code>).</span></header>
<svg id="s" viewBox="0 0 1000 560"><defs>
<marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#222"/></marker>
<marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#c33"/></marker>
<marker id="ab" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#17a"/></marker>
<marker id="ag" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#777"/></marker></defs>
<g id="edges"></g><g id="nodes"></g></svg><div id="out"></div>
<script>
const D=/*DATA*/;
const xs0=D.compartments.map(c=>D.pos[c][0]), ys0=D.compartments.map(c=>D.pos[c][1]);
const minx=Math.min(...xs0), maxx=Math.max(...xs0), midy=(Math.min(...ys0)+Math.max(...ys0))/2;
const S=Math.min(95, 880/(maxx-minx+D.W+0.5)), OX=60+D.W*S/2-minx*S, OY=280+midy*S;   // model units -> pixels, fitted once
const NS="http://www.w3.org/2000/svg";
let pos=JSON.parse(JSON.stringify(D.pos));
const w=D.W*S, h=D.H*S;
const px=c=>[OX+pos[c][0]*S, OY-pos[c][1]*S];
function el(n,a,p){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e}
function edgePt(c,tx,ty){const [x,y]=px(c);const dx=tx-x,dy=ty-y;const k=Math.min(w/2/Math.max(Math.abs(dx),1e-9),h/2/Math.max(Math.abs(dy),1e-9));
  return [x+dx*Math.min(k,1)*1.0,y+dy*Math.min(k,1)*1.0]}
function curve(p,q,bend){const mx=(p[0]+q[0])/2,my=(p[1]+q[1])/2,dx=q[0]-p[0],dy=q[1]-p[1];
  const cx=mx+bend*dy*0.5,cy=my-bend*dx*0.5;return `M${p[0]},${p[1]} Q${cx},${cy} ${q[0]},${q[1]}`}
function draw(){
  const g=document.getElementById('edges');g.innerHTML='';
  const used={};
  const merged={};D.flows.forEach(f=>{const k=[f.src,f.dst,f.infection].join('|');if(merged[k])merged[k].rate+=' + '+f.rate;else merged[k]=Object.assign({},f)});
  Object.values(merged).forEach((f,i)=>{
    const col=f.infection?'#c33':'#222', mk=f.infection?'ar':'ah', dash=f.infection?'7 4':'';
    if(f.src&&f.dst){
      const a=px(f.src),b=px(f.dst);
      const key=[f.src,f.dst].sort().join('|'); used[key]=(used[key]||0)+1;
      const bend=(f.src<f.dst?1:-1)*0.18*used[key]*(used[key]>1?1:0)+ (Object.values(merged).some(o=>o.src===f.dst&&o.dst===f.src)?0.25:0);
      const p=edgePt(f.src,b[0],b[1]),q=edgePt(f.dst,a[0],a[1]);
      el('path',{d:curve(p,q,bend),fill:'none',stroke:col,'stroke-width':2,'stroke-dasharray':dash,'marker-end':`url(#${mk})`},g);
      const m=[(p[0]+q[0])/2+bend*(q[1]-p[1])*0.25,(p[1]+q[1])/2-bend*(q[0]-p[0])*0.25];
      lab(g,m,f.rate,col);
    }else if(f.dst){if(D.links.some(l=>l.kind==='production'&&l.b===f.dst))return;const [x,y]=px(f.dst);el('path',{d:`M${x-w/2+14},${y-h/2-46} L${x-w/2+14},${y-h/2}`,stroke:'#2a7','stroke-width':2,'marker-end':'url(#ah)',fill:'none'},g);lab(g,[x-w/2+14,y-h/2-52],'∅  '+f.rate,'#2a7')}
    else if(f.src){const [x,y]=px(f.src);el('path',{d:`M${x},${y+h/2} L${x},${y+h/2+40}`,stroke:'#777','stroke-width':2,'marker-end':'url(#ag)',fill:'none'},g);lab(g,[x+8,y+h/2+52],f.rate+'  → ∅','#777')}
  });
  D.links.forEach(l=>{
    const to=l.b.includes('->')?l.b.split('->'):[l.b];
    const a=px(l.a); let tgt;
    if(to.length==2){const p1=px(to[0]),p2=px(to[1]);tgt=[(p1[0]+p2[0])/2,(p1[1]+p2[1])/2+4]}else tgt=px(to[0]);
    const p=edgePt(l.a,tgt[0],tgt[1]);const col=l.kind==='production'?'#17a':'#d66';
    el('path',{d:curve(p,tgt,0.35),fill:'none',stroke:col,'stroke-width':1.6,'stroke-dasharray':'2 4','marker-end':l.kind==='production'?'url(#ab)':'url(#ar)',opacity:0.85},g);
  });
  D.compartments.forEach(c=>{const b=document.getElementById('b_'+c);const [x,y]=px(c);b.setAttribute('transform',`translate(${x-w/2},${y-h/2})`)});
  document.getElementById('out').textContent=JSON.stringify(layout());
}
function lab(g,p,t,col){const e=el('text',{x:p[0],y:p[1],'text-anchor':'middle','font-size':12,fill:col,style:'paint-order:stroke;stroke:#fff;stroke-width:4px'},g);e.textContent=t}
function layout(){const o={};D.compartments.forEach(c=>o[c]=[+pos[c][0].toFixed(3),+pos[c][1].toFixed(3)]);return o}
const nodes=document.getElementById('nodes');
D.compartments.forEach(c=>{
  const inf=D.infected.includes(c);const g=el('g',{id:'b_'+c,class:'box'},nodes);
  el('rect',{width:w,height:h,rx:10,fill:inf?'#fde3e3':'#e3eefc',stroke:inf?'#a33':'#36c','stroke-width':2.5},g);
  const t=el('text',{x:w/2,y:h/2+7,'text-anchor':'middle','font-size':22,'font-weight':'bold'},g);t.textContent=c;
  g.addEventListener('pointerdown',ev=>{g.setPointerCapture(ev.pointerId);g._drag=true});
  g.addEventListener('pointermove',ev=>{if(!g._drag)return;const sv=document.getElementById('s');const r=sv.getBoundingClientRect();
    const k=Math.min(r.width/1000,r.height/560);const offx=(r.width-1000*k)/2,offy=(r.height-560*k)/2;
    const X=(ev.clientX-r.left-offx)/k,Y=(ev.clientY-r.top-offy)/k;pos[c]=[(X-OX)/S,(OY-Y)/S];draw()});
  g.addEventListener('pointerup',()=>{g._drag=false});
});
document.getElementById('t').textContent=D.name+' — layout';
document.getElementById('reset').onclick=()=>{pos=JSON.parse(JSON.stringify(D.pos));draw()};
document.getElementById('copy').onclick=()=>navigator.clipboard&&navigator.clipboard.writeText(JSON.stringify(layout()));
document.getElementById('dl').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(layout(),null,1)],{type:'application/json'}));a.download='layout.json';a.click()};
draw();
</script></body></html>"""
