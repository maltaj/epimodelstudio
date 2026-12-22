"""Compartment diagram. Solid arrows move individuals between compartments; flows driven by ANOTHER compartment
(e.g. force of infection from I or B, shedding I -> B) are shown with dotted influence arrows, so no compartment
looks isolated when the equations couple it."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np
import sympy as sp
from .symbols import ALIASES, sym_tex

W, H, GAP = 1.2, 0.8, 2.3
ROW = 5.0                      # vertical distance between rows of compartments


def _names(e):
    """Multi-letter plain names (bB, Npop) would render as run-together italics; set them upright with \\mathrm."""
    out = {}
    for s in e.free_symbols:
        if s.name in ALIASES:                                          # lam -> \lambda
            out[s] = ALIASES[s.name]
            continue
        n = sp.latex(s)
        if len(s.name) == 2 and s.name[0].islower() and s.name[1].isupper():      # bB -> b_B, bI -> b_I
            out[s] = f"{s.name[0]}_{{{s.name[1]}}}"
        elif len(s.name) > 1 and "\\" not in n and "_" not in n:
            out[s] = r"\mathrm{" + s.name + "}"
    return out


def _tex(e):
    try: return "$" + sp.latex(e, symbol_names=_names(e), mul_symbol=None) + "$"
    except Exception: return str(e)


def _mid(p1, p2, rad):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    return ((p1[0] + p2[0]) / 2 + 0.5 * rad * dy, (p1[1] + p2[1]) / 2 - 0.5 * rad * dx)


def _total_sums(model):
    """Sums of three or more whole compartments (a population total written out, such as Sh+Eh+Ih+Rh) -> a short symbol N_h.
    Without this the total is mistaken for several couplings and makes every label several lines long."""
    comp = set(model.x.values())
    sums = {}
    for e in model.fluxes_N:
        for sub in sp.preorder_traversal(e):
            if isinstance(sub, sp.Add) and len(sub.args) >= 3 and all(a in comp for a in sub.args) and sub not in sums:
                sums[sub] = sub
    taken = {str(x) for x in model.parameters} | set(model.compartments)
    out = {}
    for k, add in enumerate(sorted(sums, key=lambda t: str(t)), 1):
        names = sorted(str(a) for a in add.args)
        tails = {n[1:] for n in names}
        nm = "N_" + tails.pop() if len(tails) == 1 and next(iter(tails)) else f"N_{k}"
        while nm in taken: nm += "x"
        taken.add(nm)
        out[add] = sp.Symbol(nm)
    return out


def _rows(model):
    """Default placement: compartments joined by flows form one chain, drawn as one row; separate chains (humans, mosquitoes)
    get separate rows. Returns {compartment: (x, y)}."""
    cs = model.compartments
    parent = {c: c for c in cs}
    def find(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]; c = parent[c]
        return c
    for f in model.flows:
        if f.src is not None and f.dst is not None:
            parent[find(f.src)] = find(f.dst)
    comps = {}
    for c in cs:
        comps.setdefault(find(c), []).append(c)
    chains = [m for m in comps.values() if len(m) > 1]
    if chains:                                                    # a compartment with no flow between compartments (B, spores) joins the main row
        for m in comps.values():
            if len(m) == 1:
                chains[0].extend(m)
        comps = dict(enumerate(chains))
        for m in comps.values():
            m.sort(key=cs.index)
    gap = ROW if any(f.src is None or f.dst is None for f in model.flows) else 3.4      # room for the arrows from and to outside
    pos = {}
    for r, members in enumerate(comps.values()):
        for i, c in enumerate(members):
            pos[c] = (i * (W + GAP), -r * gap)
    return pos


def draw(model, path):
    cs = model.compartments
    pos = model.positions or _rows(model)
    sym2c = {model.x[c]: c for c in cs}
    tot = _total_sums(model)
    fig_w = max(7.5, 0.69 * (max(x for x, _ in pos.values()) - min(x for x, _ in pos.values()) + 3.2))
    y_span = max(y for _, y in pos.values()) - min(y for _, y in pos.values())
    legend = []                                                     # (text) lines listed under the picture
    fig, ax = plt.subplots(figsize=(fig_w, max(3.4 if y_span == 0 else 4.6, 0.69 * (y_span + 4.6) + 1.0)))
    ax.set_aspect("equal"); ax.axis("off")
    for c in cs:
        x, y = pos[c]; inf = c in model.infected
        ax.add_patch(FancyBboxPatch((x - W / 2, y - H / 2), W, H, boxstyle="round,pad=0.03",
                     fc="#fde3e3" if inf else "#e3eefc", ec="#a33" if inf else "#36c", lw=1.8, zorder=3))
        ax.text(x, y, c, ha="center", va="center", fontsize=16, fontweight="bold", zorder=4)

    def label(pt, txt, color, dy=0.0):
        ax.text(pt[0], pt[1] + dy, txt, ha="center", va="center", fontsize=9.5, color=color, zorder=5,
                bbox=dict(fc="white", ec="none", pad=1.2, alpha=0.9))

    def short(tex, plain, what, color):
        """A long rate would hide its neighbours: show [k] on the arrow and list the full rate under the picture."""
        if len(plain) <= 26:
            return tex
        legend.append((len(legend) + 1, what, tex))
        return f"[{len(legend)}]"

    def arrow(p1, p2, rad=0.0, ls="-", color="#222", lw=1.7, style="-|>", z=2, alpha=1.0):
        ax.add_patch(FancyArrowPatch(p1, p2, connectionstyle=f"arc3,rad={rad}", arrowstyle=style, mutation_scale=15,
                                     lw=lw, ls=ls, color=color, shrinkA=0, shrinkB=0, zorder=z, alpha=alpha))

    def name(c): return "outside" if c is None else c.replace("_", r"\_")
    # merge parallel flows of the same kind (same src, dst, infection flag): one arrow, summed flux
    groups = {}
    for f, e in zip(model.flows, model.fluxes_N):
        groups.setdefault((f.src, f.dst, f.infection), []).append((f, e.xreplace(tot)))
    n_out = {}; seen_pair = {}; placed = []                      # label positions already used by curved arrows
    for (src, dst, infection), items in groups.items():
        flux = sp.simplify(sum(e for _, e in items))
        custom = [f.label for f, _ in items if f.label]
        color = "#c33" if infection else "#222"
        what = f"{name(src)} to {name(dst)}"
        lab = " , ".join(custom) if custom else short(_tex(sp.factor_terms(sp.simplify(flux))), str(flux), what, color)
        catalysts = [sym2c[s] for s in flux.free_symbols if s in sym2c and sym2c[s] not in (src, dst)]
        catalysts = sorted(set(catalysts), key=cs.index)
        if src is None and dst is not None:
            x, y = pos[dst]
            if not catalysts:                                   # constant / self-proportional recruitment from outside
                arrow((x - 0.4, y + 1.75), (x - 0.4, y + H / 2 + 0.03), color="#2a7")
                ax.text(x - 0.4, y + 1.9, "∅", ha="center", fontsize=14, color="#2a7")
                label((x - 0.4, y + 1.1), lab, "#2a7")
            else:                                               # production of dst driven by other compartment(s): shedding etc.
                for c in catalysts:
                    (x1, y1), (x2, y2) = pos[c], pos[dst]
                    k = seen_pair.setdefault((c, dst), 0); seen_pair[(c, dst)] += 1
                    rad = 0.45 if abs(cs.index(c) - cs.index(dst)) > 1 else 0.0
                    sgn = 1 if x2 >= x1 else -1
                    s = sgn * (W / 2 + 0.03)
                    p1 = (x1 + s, y1 - 0.2) if rad == 0 else (x1, y1 - H / 2 - 0.03)
                    p2 = (x2 - s, y2 - 0.2) if rad == 0 else (x2, y2 - H / 2 - 0.03)
                    arrow(p1, p2, rad=(rad if sgn > 0 else -rad) * (-1) if rad else 0.0, ls=":", color="#17a", lw=1.8)
                    m = _mid(p1, p2, (rad if sgn > 0 else -rad) * (-1) if rad else 0.0)
                    label(m, lab + "  (production)", "#17a", dy=-0.2 if rad == 0 else 0)
        elif dst is None:                                       # loss to outside
            x, y = pos[src]; k = n_out.get(src, 0); n_out[src] = k + 1
            xo = x - 0.4 + 0.4 * k; yend = y - 1.55 - 0.25 * k
            arrow((xo, y - H / 2 - 0.03), (xo, yend), color="#777")
            ax.text(xo, yend - 0.15, "∅", ha="center", fontsize=14, color="#777")
            label((xo, (y - H / 2 + yend) / 2), lab, "#555")
        else:
            (x1, y1), (x2, y2) = pos[src], pos[dst]
            same_row = abs(y1 - y2) < H / 2                     # saved layouts are rarely exactly level
            lo, hi = sorted((x1, x2))
            blocked = any(c not in (src, dst) and lo < pos[c][0] < hi and abs(pos[c][1] - (y1 + y2) / 2) < H
                          for c in cs)                           # another box stands between the two
            adj = same_row and not blocked and abs(x2 - x1) - W > 0.5     # room for a straight arrow whatever the spacing
            k = seen_pair.setdefault((src, dst), 0); seen_pair[(src, dst)] += 1
            if adj:
                sgn = 1 if x2 > x1 else -1
                off = (0.0 if sgn > 0 else -0.3) + 0.3 * k * (1 if sgn > 0 else -1)
                ym = (y1 + y2) / 2 + off                          # one height for both ends, inside both boxes: the arrow is horizontal
                p1 = (x1 + sgn * (W / 2 + 0.03), ym); p2 = (x2 - sgn * (W / 2 + 0.03), ym)
                arrow(p1, p2, ls="--" if infection else "-", color=color)
                m = _mid(p1, p2, 0); label(m, lab, color, dy=0.2 if off >= 0 else -0.2)
            else:
                sgn = 1 if x2 >= x1 else -1
                dist = max(abs(x2 - x1), 1.0)
                p1 = (x1, y1 + H / 2 + 0.03); p2 = (x2 + 0.4, y2 + H / 2 + 0.03)      # leave at the centre, arrive right of centre: clear of the recruitment arrow at x - 0.4 and of arrows that leave this box
                for bump in range(12):                          # two arcs can have the same middle (D to H and A to T): raise this one until its label is free
                    kk = k + bump
                    rad = -min(2 * (1.05 + 0.5 * kk) / dist, 0.9) * sgn if same_row else -(0.35 + 0.15 * kk) * sgn
                    m = _mid(p1, p2, rad)
                    if all(abs(m[0] - q[0]) > 1.4 or abs(m[1] - q[1]) > 0.62 for q in placed):
                        break
                placed.append(m)
                arrow(p1, p2, rad=rad, ls="--" if infection else "-", color=color)
                label(m, lab, color)
            for c in catalysts:                                  # driven by a third compartment: dotted influence arrow
                xc, yc = pos[c]
                tgt = m
                start = (xc + 0.3, yc - H / 2 - 0.03) if yc > tgt[1] + 1.0 else (xc + 0.3, yc + H / 2 + 0.03)      # clear of the exit arrows at x - 0.4
                r_ = 0.28 if xc < tgt[0] else -0.28
                arrow(start, (tgt[0], tgt[1] - 0.02), rad=r_, ls=":", color=color if infection else "#17a", lw=1.2, style="->", z=1, alpha=0.7)
    ax.set_title(f"{model.name}\nsolid: movement of individuals   dashed red: new infection   dotted: influence / production by another compartment",
                 fontsize=9.5)
    ax.autoscale_view(); ax.margins(0.12)
    tu, pu = getattr(model, "time_unit", "unspecified"), getattr(model, "pop_unit", "unspecified")
    if tu != "unspecified" or pu != "unspecified":
        ax.text(0.99, 0.01, f"time unit: {tu}   population: {pu}", transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color="#555")
    lines = [f"${sym_tex(str(sym))} = " + " + ".join(sym_tex(str(a)) for a in sorted(add.args, key=lambda t: cs.index(str(t)) if str(t) in cs else 0)) + "$"
             for add, sym in sorted(tot.items(), key=lambda kv: str(kv[1]))]
    lines += [f"[{k}]  {what}:  {tex}" for k, what, tex in legend]
    if lines:
        h_in = fig.get_figheight(); line = 0.27
        fig.set_size_inches(fig.get_figwidth(), h_in + line * len(lines) + 0.2)
        bottom = (line * len(lines) + 0.2) / fig.get_figheight()
        fig.tight_layout(rect=(0, bottom, 1, 1))
        for i, t in enumerate(lines):
            fig.text(0.03, bottom - (i + 0.7) * line / fig.get_figheight(), t, ha="left", va="center", fontsize=9, color="#333")
    else:
        fig.tight_layout()
    fig.savefig(path, dpi=140); plt.close(fig)


def connections(model):
    """Every link the diagram draws, as (from, to, kind): 'flow' (solid/dashed arrow), 'influence' (dotted arrow from a
    driving compartment onto a flow) or 'production' (dotted arrow: a compartment generates another one)."""
    sym2c = {model.x[c]: c for c in model.compartments}
    tot = _total_sums(model)
    out = set()
    for f, e in zip(model.flows, model.fluxes_N):
        e = e.xreplace(tot)
        cat = {sym2c[s] for s in e.free_symbols if s in sym2c and sym2c[s] not in (f.src, f.dst)}
        if f.src is None and f.dst is not None:
            out |= {(c, f.dst, "production") for c in cat}
        elif f.src is not None and f.dst is not None:
            out.add((f.src, f.dst, "flow")); out |= {(c, f.src + "->" + f.dst, "influence") for c in cat}
    return out
