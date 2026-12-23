"""Run the full pipeline and write an HTML (MathJax) + Markdown report with figures."""
import base64, html as _html, os, io, re
import numpy as np
import sympy as sp
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import markdown as md
from . import analysis as A
from . import backward as B
from . import verify as V
from . import metrics as MT
from . import settings as ST
from . import units as U
from . import glossary as G
from . import plain as PL
from .summary import summary as make_summary
from . import repro as RP
from . import cite as CITE
from . import bundle as BUNDLE
from . import latex as TX
from . import literature as LIT
from . import fit_report as FR_REPORT
from .diagram import draw


def L(e): return sp.latex(e)
def P(name): return sp.latex(sp.Symbol(name))
def _gl(s):
    """Glossary text as Markdown: escaped, with * and _ literal."""
    return _md(s).replace("*", "\\*").replace("_", "\\_")


def badge(s): return f"`[{s}]`"


def _md(s):
    """Text typed by the user (model name, labels, sources, warnings) made safe to place in Markdown that becomes HTML: no tags, no table breaks."""
    return _html.escape(str(s), quote=False).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


_MATH_DISPLAY = re.compile(r"\$\$.+?\$\$", re.S)
_MATH_INLINE = re.compile(r"\$[^$\n]+?\$")


def to_html(text):
    """Markdown to HTML with every math span ($...$ and $$...$$) kept verbatim. Markdown must not see the LaTeX: it turns `\\\\` (a matrix or
    align row break) into a single backslash, `\\{` into a bare brace, and a pair of underscores in subscripts into italics, which broke every
    equation system and matrix in the HTML report. The MathJax in the page reads the restored spans."""
    spans = []

    def stash(mo):
        spans.append(mo.group(0))
        return f"@@MATH{len(spans) - 1}@@"
    t = _MATH_INLINE.sub(stash, _MATH_DISPLAY.sub(stash, text))
    out = md.markdown(t, extensions=["extra"])
    return re.sub(r"@@MATH(\d+)@@", lambda mo: _html.escape(spans[int(mo.group(1))], quote=False), out)


def analyse(m):
    A.LIMITS_HIT.clear()
    r = {"model": m}
    r["wp"] = A.well_posedness(m)
    r["dfe"], r["free"] = A.dfe(m)
    r["ngm"] = A.ngm(m, r["dfe"])
    R0 = r["ngm"]["R0"]
    r["R0num"] = A.to_num(m, R0)
    FmV = (r["ngm"]["F"] - r["ngm"]["V"])
    sub = {**m.pvals, **{m.x[c]: m.init[c] for c in m.compartments}}
    r["rh_symbolic"] = len(m.infected) <= 4
    r["rh_reason"] = "dimension" if not r["rh_symbolic"] else None
    if r["rh_symbolic"]:
        got = A.bounded("Routh-Hurwitz determinants", lambda: A.hurwitz_conditions(FmV), ST.TIMEOUTS["hurwitz_symbolic_s"])
        if got is None:        # symbolic factorisation is unbounded in cost: fall back to the numeric path, labelled as such
            r["rh_symbolic"], r["rh_reason"] = False, "time limit"
        else:
            r["P"], r["a"], r["dets"] = got
            r["rh_num"] = [float(sp.N(d.subs(sub))) for d in r["dets"]]
    if not r["rh_symbolic"]:      # symbolic determinants explode beyond dimension 4 (or ran out of time): numeric path, labelled as such
        c, dets = A.hurwitz_numeric(FmV.subs(sub).evalf())
        lam = sp.Symbol("lambda")
        r["P"] = sp.Poly(sum(sp.Float(round(float(ci), 8)) * lam ** (len(c) - 1 - i) for i, ci in enumerate(c)), lam)
        r["a"], r["dets"], r["rh_num"] = list(c), [sp.Float(round(x, 8)) for x in dets], dets
    r["eig_FmV"] = np.linalg.eigvals(np.array(FmV.subs(sub).evalf(), dtype=float))
    dnum = [float(sp.N(sp.sympify(r["dfe"][m.x[c]]).subs(sub))) for c in m.compartments]
    r["dfe_num"] = dnum
    r["J_dfe_eig"] = np.linalg.eigvals(A.jac_num(m, dnum))
    r["ee_sym"], r["ee_status"], r["NT"] = A.endemic(m, r["wp"]["closed"])
    r["ee_num"], r["ee_res"] = A.numeric_endemic(m)
    r["ee_stab"] = A.endemic_stability(m, r["ee_sym"]) if r["ee_sym"] else []
    r["hopf"] = []
    if any(e["oscillatory"] for e in r["ee_stab"]):
        pn = m.sweep or next(iter(m.p))
        base = m.parameters[pn]
        try: r["hopf"] = [dict(h, param=pn) for h in A.hopf_scan(m, r["ee_sym"], pn, base * 0.2, base * 3, n=80)]
        except Exception: r["hopf"] = []
    r["base_R0"], r["sens"] = (R0, {}) if r["ngm"].get("zero") else A.sensitivity(m, R0)
    try:
        r["bb"] = B.coefficients(m, r["dfe"], R0)
        if r["bb"]["ok"]:
            c0 = r["bb"]["crit"]
            r["bb_diag"] = B.diagram(m, R0, r["bb"]["param"], c0 * 0.8, c0 * 1.25, n=28, scale=sum(dnum))
    except Exception as e:
        r["bb"] = {"ok": False, "reason": ("the disease-free states form a continuum (closed population), so the bifurcation analysis at $R_0=1$ does not apply"
                                           if r.get("free") else str(e))}
    r["verif"] = V.run_all(m, r)
    r["metrics"] = MT.metrics(m, r)
    r["limits_hit"] = [dict(x) for x in A.LIMITS_HIT]
    return r


def simulate_figs(m, r, outdir):
    t, y = A.simulate(m)
    figs = {}
    fig, ax = plt.subplots(figsize=(7, 4))
    for i, c in enumerate(m.compartments):
        ax.plot(t, y[i], label=c, lw=2)
    ax.set_xlabel(U.time_label(m)); ax.set_ylabel(U.population_label(m).capitalize()); ax.legend(); ax.grid(alpha=.3)
    ax.set_title(f"{m.name}: time series  (R0 = {r['R0num']:.3f})")
    p = os.path.join(outdir, "timeseries.png"); fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig); figs["timeseries"] = p
    # phase portrait
    s_i, i_i = 0, m.compartments.index(m.infected[0])
    fig, ax = plt.subplots(figsize=(5, 4.5))
    for k in range(6):
        y0 = np.array([m.init[c] for c in m.compartments]); y0[s_i] *= 1 - 0.1 * k; y0[i_i] += 0.02 * k + 0.005
        _, yy = A.simulate(m, y0=y0)
        ax.plot(yy[s_i], yy[i_i], lw=1.4)
    ax.plot(r["ee_num"][s_i], r["ee_num"][i_i], "k*", ms=11, label="long-run state")
    ax.set_xlabel(m.compartments[s_i]); ax.set_ylabel(m.compartments[i_i]); ax.legend(); ax.grid(alpha=.3)
    ax.set_title("Phase portrait")
    p = os.path.join(outdir, "phase.png"); fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig); figs["phase"] = p
    # parameter sweep of R0 and long-run infected
    R0 = r["ngm"]["R0"]
    name = m.sweep or next((k for k in m.p if m.p[k] in R0.free_symbols and any(
        m.p[k] in e.free_symbols for f, e in zip(m.flows, m.fluxes) if f.infection)), None)
    if name:
        base = m.parameters[name]; vals = np.linspace(base * 0.2, base * 3, 25)
        f0 = A.lam(list(m.p.values()) + list(m.tot), R0.subs({m.x[c]: m.init[c] for c in m.compartments}))
        R0s, peaks, final = [], [], []
        for v in vals:
            old = m.parameters[name]; m.parameters[name] = v
            R0s.append(float(f0(*[m.parameters[k] for k in m.p], *[float(m.pvals[t]) for t in m.tot])))
            _, yy = A.simulate(m, t_end=m.t_end)
            peaks.append(max(yy[[m.compartments.index(c) for c in m.infected]].sum(axis=0)))
            final.append(yy[m.compartments.index(m.infected[-1]), -1])
            m.parameters[name] = old
        fig, ax = plt.subplots(figsize=(6.5, 4)); ax2 = ax.twinx()
        ax.plot(vals, R0s, "k-", lw=2, label="R0"); ax.axhline(1, color="r", ls="--", lw=1)
        ax2.plot(vals, peaks, "b-o", ms=3, label="peak infected")
        ax.set_xlabel(name); ax.set_ylabel("R0"); ax2.set_ylabel("peak infected", color="b"); ax.grid(alpha=.3)
        ax.set_title(f"Sweep of {name}"); p = os.path.join(outdir, "sweep.png"); fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig); figs["sweep"] = p
    # sensitivity bars
    if r["sens"]:
        fig, ax = plt.subplots(figsize=(5.5, 3.2)); ks = list(r["sens"]); v = [r["sens"][k][1] for k in ks]
        ax.barh(ks, v, color=["#36c" if x > 0 else "#c33" for x in v]); ax.axvline(0, color="k", lw=.8)
        ax.set_xlabel("normalised forward sensitivity index of R0"); ax.set_title("R0 sensitivity")
        p = os.path.join(outdir, "sensitivity.png"); fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig); figs["sens"] = p
    bb = r.get("bb", {})
    if bb.get("ok") and r.get("bb_diag"):
        pts = r["bb_diag"]
        fig, ax = plt.subplots(figsize=(6.2, 4.2))
        for st, ls, lab in [(True, "-", "stable"), (False, "--", "unstable")]:
            q = sorted((x[1], x[2]) for x in pts if x[3] == st and x[2] > 1e-6)
            if q: ax.plot(*zip(*q), ls, marker="o", ms=3, lw=1.8, label=f"endemic, {lab}")
        d_ = sorted((x[1], 0) for x in pts if x[2] <= 1e-6)
        ax.plot(*zip(*sorted(set((x[1], 0.0) for x in pts))), color="gray", lw=1.2, label="disease-free")
        ax.axvline(1, color="r", ls=":", lw=1); ax.set_xlabel("R0"); ax.set_ylabel("infected fraction at equilibrium")
        ax.set_title(("Backward" if bb["backward"] else "Forward") + f" bifurcation (a={bb['a']:.3g}, b={bb['b']:.3g})")
        ax.legend(); ax.grid(alpha=.3)
        p = os.path.join(outdir, "bifurcation.png"); fig.tight_layout(); fig.savefig(p, dpi=140); plt.close(fig); figs["bif"] = p
    return figs


class _Blocks:
    """Collects the report as (section tag, markdown) pairs, so the same content can be assembled into different views."""
    def __init__(self): self.items, self.tag = [], "title"
    def append(self, text): self.items.append((self.tag, text))
    def __iadd__(self, texts):
        for t in texts: self.append(t)
        return self


# which sections each presentation view shows. The analysis is identical in every view; only the presentation differs.
VIEWS = {
    "overview": ["title", "plain", "fit_plain", "diagram", "params", "figures_main", "views_note", "glossary_plain"],
    "epidemiology": ["title", "plain", "summary", "diagram", "params", "metrics", "fit", "figures_all", "sens", "checks", "cite", "glossary_plain"],
    "mathematics": ["title", "summary", "equations", "wp", "dfe", "ngm", "local", "endemic", "bif", "sens", "fit", "crosscheck", "repro", "cite", "checks", "verif", "lit", "glossary_math"],
    "everything": ["title", "plain", "summary", "diagram", "params", "equations", "wp", "dfe", "ngm", "local", "endemic", "bif", "sens", "sim", "metrics",
                   "fit", "crosscheck", "repro", "cite", "checks", "verif", "lit", "glossary_math"],
}
VIEW_NAMES = {"overview": "Overview", "epidemiology": "Epidemiology", "mathematics": "Mathematics", "everything": "Everything"}


def build_markdown(m, r, figs, outdir, view="everything"):
    return _assemble(build_blocks(m, r, figs, outdir), view)


def _assemble(blocks, view):
    want = VIEWS[view]
    return "\n".join(t for tag, t in blocks if any(x in want for x in tag.split("|")))


def build_blocks(m, r, figs, outdir):
    n = len(m.compartments); R0 = r["ngm"]["R0"]
    S = _Blocks()
    S.tag = "title"
    S.append(f"# {_md(m.name)}: analysis report\n")
    S.append("Each result is labelled `[DERIVED]` (derived symbolically), `[CHECKED NUMERICALLY]` or `[NOT DECIDED]`.\n")
    fit = r.get("fit")
    if fit:
        S.append(FR_REPORT.NOTE + "\n")
    S.tag = "plain"
    S.append(PL.overview_markdown(m, r, badge))
    if fit:
        S.tag = "fit_plain"
        S.append(FR_REPORT.plain_statement(fit))
    S.tag = "summary"
    S.append("## Summary\n")
    S.append("| Result | Finding | Status |\n|---|---|---|")
    for item, text, lab in make_summary(m, r):
        S.append(f"| {item} | {text} | {badge(lab)} |")
    if m.warnings or getattr(m, "dfe_notes", []):
        S.append(f"\n**{len(m.warnings) + len(getattr(m, 'dfe_notes', []))} model warning(s)** — see *Model checks* at the end of this report; they usually point to a typo.")
    S.append("\nDetails, derivations and proofs follow.\n")
    S.tag = "diagram"
    S.append("## 1. Compartment diagram\n\n![diagram](diagram.png)\n")
    S.tag = "params"
    if U.has_unit_info(m):
        S.append(f"Time unit: **{m.time_unit if m.time_unit != 'unspecified' else 'not declared'}**. Population unit: "
                 f"**{U.population_label(m) if m.pop_unit != 'unspecified' else 'not declared'}**.\n")
        S.append("| Parameter | Meaning | Value | Unit | As entered | Range | Source |\n|---|---|---|---|---|---|---|\n" + "\n".join(
            f"| ${P(x['name'])}$ | {_md(x['label'])} | {x['value']:g} | {_md(x['unit'])} | {_md(x['entered'])} | {_md(x['range'])} | {_md(x['source'])} |" for x in U.param_rows(m)) + "\n")
        if getattr(m, "observations", None):
            S.append("Observations declared (not used by the analysis): " + "; ".join(
                f"{_md(o['name'])} = {o['quantity']} (reporting fraction {o['reporting_fraction']:g})" for o in m.observations) + ".\n")
    else:
        S.append("Parameters: " + ", ".join(f"${P(k)}={v}$" for k, v in m.parameters.items()) + ".\n")
    S.tag = "equations"
    S.append("## 2. Governing equations\n\n$$\\begin{aligned}\n" + " \\\\\n".join(
        rf"\frac{{d{c}}}{{dt}} &= {L(m.display_rhs(c))}" for c in m.compartments) + "\n\\end{aligned}$$\n")
    S.tag = "wp"
    S.append("## 3. Well-posedness " + badge(r["wp"]["status"]) + "\n\n" + r["wp"]["text"] + "\n")
    d = r["dfe"]
    S.tag = "dfe"
    S.append("## 4. Disease-free equilibrium " + badge(V.status(r, "dfe", A.DERIVED)) + "\n\nSet the infected compartments "
             + ", ".join(m.infected) + " to zero and solve the remaining equations $=0$:\n\n$$E_0 = (" +
             ", ".join(L(d[m.x[c]]) for c in m.compartments) + ")$$\n")
    if r["free"]:
        S.append(f"The compartments {', '.join(map(str, r['free']))} are undetermined: the DFE is a **continuum (line/plane) of equilibria**. "
                 "Values are taken from the initial conditions, and the formulas below give the *control* reproduction number $R_c$ at that state.\n")
    ng = r["ngm"]
    S.tag = "ngm"
    S.append("## 5. Reproduction number (next-generation matrix) " + badge(V.status(r, "R0", A.DERIVED if A.r0_exact(ng) else A.NUM)) +
             "\n\nTheorem (van den Driessche & Watmough, 2002). Write the infected subsystem as $\\dot x = \\mathcal F - \\mathcal V$ with "
             "$\\mathcal F$ = new infections and $\\mathcal V$ = all other transitions. At $E_0$ let $F=D\\mathcal F$, $V=D\\mathcal V$; "
             "then $R_0=\\rho(FV^{-1})$, and $E_0$ is locally asymptotically stable if $R_0<1$ and unstable if $R_0>1$ "
             "(assumptions A1–A5 hold for models built from flows with non-negative new-infection terms).\n\n"
             f"$$F = {L(ng['F'])},\\quad V = {L(ng['V'])}$$\n\n$$FV^{{-1}} = {L(ng['K'])}$$\n\n" +
             ("$$R_0 = 0$$\n\nNew infections vanish to first order at the disease-free state (for example an incidence proportional to $I^2$), so $F=0$: a small "
              "outbreak can **never** invade, for any parameter values, and the disease-free state is always locally stable. An endemic state, if one exists, can "
              "only be reached from a sufficiently large initial infection (bistability); $R_0$ is not the threshold parameter for this model.\n" if ng.get("zero") else
              f"$$R_0 = {L(R0)} \\approx {r['R0num']:.4f}$$\n" if ng.get("closed_form", True) else
              f"No closed form for the spectral radius was found within the time limit, so $R_0=\\rho(FV^{{-1}})$ is evaluated **numerically**: $R_0\\approx {r['R0num']:.4f}$. " + badge(A.NUM) + "\n"))
    S.tag = "local"
    S.append("## 6. Local stability of the DFE\n")
    S.append("**Infected subsystem** (the part that decides invasion) has matrix $F-V$ with characteristic polynomial\n\n"
             f"$$P(\\lambda) = {L(r['P'].as_expr())}$$\n\n" +
             ("By the **Routh–Hurwitz criterion**, all roots have negative real part iff the Hurwitz determinants satisfy $\\Delta_k>0$:\n\n" if r["rh_symbolic"] else
              "By the **Routh–Hurwitz criterion**, all roots have negative real part iff the Hurwitz determinants satisfy $\\Delta_k>0$. "
              + ("The infected subsystem has more than 4 compartments, so symbolic determinants are impractical" if r.get("rh_reason") != "time limit" else "The symbolic computation of the determinants exceeded its time limit")
              + "; the coefficients and determinants below are **evaluated numerically at your parameter values**:\n\n")
             + "\n".join(f"- $\\Delta_{k+1} = {L(dd)}$  (numeric: {r['rh_num'][k]:.5g})" for k, dd in enumerate(r["dets"])) + "\n")
    stable = all(x > 0 for x in r["rh_num"]) and np.all(r["eig_FmV"].real < 0)
    S.append(f"Numerically, eigenvalues of $F-V$: {', '.join(f'{z.real:.4g}' + (f'{z.imag:+.3g}i' if abs(z.imag)>1e-12 else '') for z in r['eig_FmV'])}. "
             f"Hence the infected subsystem is **{'stable' if stable else 'unstable'}** at these parameters, consistent with $R_0 {'<' if r['R0num']<1 else '>'} 1$. "
             + badge(V.status(r, "local", A.DERIVED if r["rh_symbolic"] else A.NUM)) + "\n")
    S.append("Full Jacobian at $E_0$, numeric eigenvalues: " + ", ".join(f"{z.real:.4g}" + (f"{z.imag:+.3g}i" if abs(z.imag) > 1e-12 else "") for z in r["J_dfe_eig"]) +
             (". Zero eigenvalues here come from the continuum of equilibria (non-hyperbolic directions): stability along the line is neutral, and invasion is governed by $R_c$." if r["free"] else ".") + " " + badge(A.NUM) + "\n")
    S.tag = "endemic"
    S.append("## 7. Endemic equilibrium\n")
    if r["ee_num"][[m.compartments.index(c) for c in m.infected]].sum() < 1e-6:
        S.append("Starting from the given initial state the infection **dies out**: the simulation converges to the disease-free state. " + ("Other (endemic) equilibria may still exist for these parameters: see the bifurcation section below. " if r.get("bb", {}).get("backward") else "No endemic equilibrium is reached. ") + badge(A.NUM) + "\n")
    elif r["ee_sym"]:
        for s in r["ee_sym"]:
            S.append("$$E^* = (" + ", ".join(L(s.get(m.x[c], m.x[c])) for c in m.compartments) + ")$$\n")
        s0 = r["ee_sym"][0]; Rm1 = R0 - 1; proved = True; ks = []
        for c in m.compartments:
            v = s0.get(m.x[c], m.x[c])
            if c in m.infected or sp.simplify(v.subs(m.x[m.infected[0]], 0)) != v:
                k = sp.simplify(v / Rm1)
                if k.is_positive: ks.append((c, k))
                else: proved = False
        if proved and ks:
            S.append("Each disease-related component factors as $x_i^* = k_i\\,(R_0-1)$ with $k_i>0$: " +
                     ", ".join(f"$k_{{{c}}}={L(k)}$" for c, k in ks) +
                     ". Hence the endemic equilibrium exists in the positive orthant **if and only if $R_0>1$**. " + badge(A.DERIVED) + "\n")
        else:
            S.append("Existence condition: all components of $E^*$ must be positive; the sign pattern could not be reduced to a single threshold symbolically. " + badge(A.NODEC) + "\n")
    else:
        S.append("No closed-form endemic equilibrium found symbolically. " + badge(A.NODEC) + "\n")
    if r["ee_stab"]:
        S.append("**Local stability of each endemic equilibrium at these parameters** (eigenvalues of the Jacobian, evaluated numerically) " + badge(A.NUM) + ":\n")
        for k, e in enumerate(r["ee_stab"], 1):
            ev_ = ", ".join(f"{z.real:.4g}" + (f"{z.imag:+.3g}i" if abs(z.imag) > 1e-12 else "") for z in e["eig"])
            S.append(f"- $E^*_{k}=({', '.join(f'{v:.4g}' for v in e['point'])})$: **{'stable' if e['stable'] else 'unstable'}**"
                     + (" (oscillatory approach: complex eigenvalues)" if e["oscillatory"] else "") + f"; eigenvalues {ev_}")
        S.append("")
    for h in r.get("hopf", []):
        S.append(f"**Hopf candidate.** As ${P(h['param'])}$ varies, the leading eigenvalue pair of endemic branch {h['branch'] + 1} crosses the imaginary axis at "
                 f"${P(h['param'])}\\approx {h['value']:.6g}$ with frequency $\\omega\\approx {h['frequency']:.4g}$ ({h['direction']}). Near this value sustained "
                 "oscillations (a limit cycle) can appear. " + badge(A.NUM) + " (the crossing is located numerically; the direction and stability of the cycle are not computed).\n")
    ee = r["ee_num"]
    S.append("Long-run state found by integrating and refining with a root finder: $(" + ", ".join(f"{v:.5g}" for v in ee) + f")$, residual {r['ee_res']:.1e}. " + badge(A.NUM) + "\n")
    try:
        ev = np.linalg.eigvals(A.jac_num(m, ee))
        S.append("Eigenvalues of the Jacobian there: " + ", ".join(f"{z.real:.4g}" + (f"{z.imag:+.3g}i" if abs(z.imag) > 1e-12 else "") for z in ev) + ".\n")
        if r["R0num"] > 1 and ee[[m.compartments.index(c) for c in m.infected]].sum() > 1e-6:
            w, wts, inc = A.lyapunov_evidence(m, ee)
            S.append(f"**Global stability.** Volterra-type candidate $V=\\sum c_i(x_i-x_i^*\\ln x_i)$ over {', '.join(inc)} "
                     f"(LP-optimised weights {np.round(wts, 3).tolist()}): largest sampled $\\dot V$ is {w:.3g} "
                     f"({'never positive in the sample' if w <= 1e-9 else 'positive somewhere: no non-negative weights make it non-increasing on the sample'}). "
                     "This is numerical evidence only, not a proof; a proof needs a model-specific Lyapunov function. " + badge(A.NUM) + "\n")
    except Exception:
        pass
    bb = r.get("bb", {})
    S.tag = "bif"
    S.append("## 7b. Bifurcation at $R_0=1$ (forward or backward?)\n")
    if bb.get("ok"):
        S.append("Theorem (Castillo-Chavez & Song, 2004, Thm 4.1). Take $\\beta^*$ := the value of the bifurcation parameter "
                 f"${P(bb['param'])}$ with $R_0=1$, here ${P(bb['param'])}^*={L(bb['crit_sym'])}\\approx {bb['crit']:.5g}$. Let $w,v$ be the right and left null vectors of the Jacobian at "
                 "$(E_0,\\beta^*)$ with $v\\cdot w=1$ and $w>0$ on the infected compartments. If all other eigenvalues have negative real part, "
                 "define $a=\\sum v_k w_i w_j\\,\\partial^2 f_k/\\partial x_i\\partial x_j$ and $b=\\sum v_k w_i\\,\\partial^2 f_k/\\partial x_i\\partial \\beta$ at $(E_0,\\beta^*)$. "
                 "With $b>0$: $a<0$ gives a forward bifurcation, $a>0$ a **backward** bifurcation (a stable endemic state coexists with the stable DFE for $R_0<1$).\n")
        S.append(f"Computed: $a={bb['a']:.5g}$, $b={bb['b']:.5g}$; remaining eigenvalues have negative real part: **{bb['assumptions_ok']}**. "
                 f"**Verdict: {bb['classification']}.** " + badge(A.NUM if bb['assumptions_ok'] else A.NODEC) +
                 " (the theorem is rigorous; $a,b$ are evaluated numerically at your parameter values).\n")
        if "bif" in figs: S.append("![bif](bifurcation.png)\n")
        if bb["backward"]: S.append("**Consequence:** reducing $R_0$ just below 1 may *not* eliminate the disease; $R_0$ must be pushed below the saddle-node value $R_c<1$ visible in the diagram.\n")
    else:
        S.append(f"Not applicable or not decided: {bb.get('reason', 'n/a')} " + badge(A.NODEC) + "\n")
    S.tag = "sens"
    S.append("## 8. R0 sensitivity\n\nNormalised forward sensitivity index $\\Upsilon_p = \\frac{\\partial R_0}{\\partial p}\\frac{p}{R_0}$ " + badge(V.sens_label(r)) + ":\n")
    for k, (dsym, dn) in r["sens"].items():
        S.append(f"- ${P(k)}$: $\\Upsilon = {L(dsym)}$ = {dn:+.3f}")
    S.tag = "figures_main"
    if "timeseries" in figs:
        S.append("## The outbreak over time\n\n![timeseries](" + os.path.basename(figs["timeseries"]) + ")\n")
    S.tag = "sim|figures_all"
    S.append("\n## 9. Simulation\n")
    for k, cap in [("timeseries", "Time series"), ("phase", "Phase portrait"), ("sweep", "Parameter sweep"), ("sens", "Sensitivity")]:
        if k in figs: S.append(f"**{cap}**\n\n![{k}]({os.path.basename(figs[k])})\n")
    S.tag = "metrics"
    S.append("\n## 9b. Outcome measures\n")
    S.append("The numbers a reader usually asks for first. Each states the conditions under which it means what it says, and has been re-checked independently.\n")
    for x in r["metrics"]["rows"]:
        S.append(f"**{x['name']}** {badge(x['label'])}\n\n{x['text']}\n")
        if x["conditions"]:
            S.append("*Conditions:*\n" + "\n".join(f"- {c}" for c in x["conditions"]) + "\n")
        if x["checks"]:
            S.append("*Cross-check:*\n" + "\n".join(f"- {c['status']}: {c['name']}. {c['detail']}" for c in x["checks"]) + "\n")
    if fit:
        S.tag = "fit"
        S += FR_REPORT.section_markdown(fit, badge, r.get("fit_fig"))
    S.tag = "crosscheck"
    S.append("## 10. Cross-checks\n")
    sim_t, sim_y = A.simulate(m, t_end=m.t_end * 10)
    last = sim_y[:, -1]; ok_ee = np.allclose(last, ee, atol=1e-4)
    thr = "persists" if sum(ee[[m.compartments.index(c) for c in m.infected]]) > 1e-6 else "dies out"      # the settled long-run state, not a fixed horizon
    S.append(f"- Long-run simulation: disease {thr}; R0 = {r['R0num']:.3f}. "
             + ("✔ consistent with the threshold theorem" if (thr == 'persists') == (r['R0num'] > 1) else "⚠ MISMATCH with the threshold theorem (check model, or R0 close to 1 / continuum case)") + ".")
    S.append(f"- Simulation to $t={m.t_end * 10:g}$ vs the settled long-run state: {'✔ agree' if ok_ee else 'differ (the system is still converging at that time, which is normal when births, deaths or waning immunity are slow, or the equilibrium is not isolated)'}.")
    S.tag = "repro"
    S.append("\n## Appendix: Reproducibility\n")
    S.append("Everything needed to repeat this analysis exactly. The model is stored in `model.json` and the settings in `run_record.json` "
             "(both included in the bundle). Rerun with `python -m epimodelstudio reproduce <folder>`: it recomputes the results and compares "
             "them with the digest below.\n")
    for k, v in RP.appendix_items(r["record"]):
        S.append(f"- **{k}:** `{v}`" if "SHA" in k else f"- **{k}:** {v}")
    S.tag = "cite"
    S.append("\n## Appendix: How to cite and methods text\n")
    S.append("Citation for this analysis (it names the tool, its version and the exact model):\n")
    S.append("> " + _md(CITE.citation(m, r["record"])) + "\n")
    S.append("Methods paragraph, to be edited to fit the paper:\n")
    S.append("> " + _md(CITE.methods_paragraph(m, r["record"], r.get("fit"))) + "\n")
    S.append("The same text, with BibTeX and the references, is in `how_to_cite.txt` in the bundle.\n")
    S.tag = "checks"
    S.append("\n## Model checks\n")
    allw = list(m.warnings) + list(getattr(m, "dfe_notes", []))
    if allw:
        S.append("The model definition passed validation (no errors) but the following structures are suspicious:\n")
        S += [f"- {_md(w)}" for w in allw]
    else:
        S.append("The model definition passed all validation checks: names, rates (non-negative, vanishing when a compartment is empty), "
                 "connectivity, infection flags and initial values. No warnings.")
    S.tag = "verif"
    S.append("\n## 11. Computational verification\n")
    S.append("Independent checks run automatically on this model. Symbolic results are re-evaluated with plain numerics at random "
             "parameter sets around your values; simulations are repeated with different integrators. A failed check downgrades the "
             "label of the result it covers to `[NOT DECIDED]`.\n")
    for x in r["verif"]["rows"]:
        mark = {"pass": "✔", "FAIL": "✘ FAILED", "skipped": "–"}[x["status"]]
        S.append(f"- {mark} {x['name']}: {x['detail']}")
    if r["verif"]["any_fail"]:
        S.append("\n**Warning:** at least one check failed; treat the affected results with caution.")
        S.append(LIT.tiny_infected_note(m, True))
    S.tag = "lit"
    S.append(LIT.section_markdown(m, r["R0num"]))
    S.tag = "views_note"
    S.append("\n---\n*This is the Overview: plain-language findings with their trust labels. The Epidemiology view adds the outcome measures and "
             "simulations; the Mathematics view adds the equations, derivations and proofs. All views rest on the same analysis.*\n")
    used = PL.plain(m, r)["terms"] + (FR_REPORT.GLOSSARY_IDS if r.get("fit") else [])
    for tag, level in (("glossary_plain", "plain"), ("glossary_math", None)):     # Overview and Epidemiology: plain terms only
        S.tag = tag
        S.append("\n## Terms used in this report\n")
        for e in G.entries(used, level):
            S.append(f"- **{_gl(e['term'])}.** {_gl(e['short'])} *Example:* {_gl(e['example'])} *Formally:* `{e['formal']}` *Source:* {_gl(e['refs'][0])}.")
    return S.items


HTML = """<!doctype html><html><head><meta charset="utf-8"><title>{t}</title>
<script>window.MathJax={{tex:{{inlineMath:[['$','$']],displayMath:[['$$','$$']]}}}};</script>
<script async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
<style>body{{font-family:system-ui,sans-serif;max-width:860px;margin:2em auto;padding:0 1em;line-height:1.55}}
img{{max-width:100%}}mjx-container[display="true"]{{overflow-x:auto;overflow-y:hidden;max-width:100%;padding:.2em 0}}code{{background:#eef;padding:1px 5px;border-radius:4px}}
nav.views{{position:sticky;top:0;background:#fff;padding:.6em 0;border-bottom:1px solid #ccd;margin-bottom:1em;z-index:5}}
nav.views button{{font:inherit;padding:.35em .9em;margin-right:.4em;border:1px solid #99a;border-radius:6px;background:#f4f4fb;cursor:pointer}}
nav.views button.on{{background:#334;color:#fff}}
section.view{{display:none}}section.view.on{{display:block}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccd;padding:.3em .6em;vertical-align:top}}
nav.views button#printbtn{{display:none;float:right}}
@page{{margin:16mm 14mm}}
@media print{{
body{{max-width:none;margin:0;padding:0;font-size:10.5pt;line-height:1.45;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
nav.views{{display:none}}
h1,h2,h3,h4{{break-after:avoid;page-break-after:avoid}}
img,table,pre,blockquote,li,mjx-container[display="true"]{{break-inside:avoid;page-break-inside:avoid}}
h2{{break-before:auto}}
a{{color:inherit;text-decoration:none}}
body[data-view="overview"] h1::after{{content:" - Overview";font-weight:400}}
body[data-view="epidemiology"] h1::after{{content:" - Epidemiology view";font-weight:400}}
body[data-view="mathematics"] h1::after{{content:" - Mathematics view";font-weight:400}}
body[data-view="everything"] h1::after{{content:" - Full report";font-weight:400}}
}}</style></head><body>
<h1>{t}</h1>
<nav class="views" aria-label="Choose a view of the same analysis">{nav}</nav>
{b}
<noscript><style>section.view{{display:block}}</style></noscript>
<script>
function show(v){{document.querySelectorAll('section.view').forEach(function(e){{e.classList.toggle('on',e.dataset.view===v)}});
document.querySelectorAll('nav.views button[data-view]').forEach(function(e){{e.classList.toggle('on',e.dataset.view===v)}});document.body.dataset.view=v;window.scrollTo(0,0);}}
document.querySelectorAll('nav.views button[data-view]').forEach(function(e){{e.addEventListener('click',function(){{show(e.dataset.view)}})}});
var pb=document.getElementById('printbtn');if(window.top===window.self){{pb.style.display='inline-block';pb.addEventListener('click',function(){{window.print()}});}}
show('overview');
</script></body></html>"""


def run(m, outdir="out", fit=None):
    """Analyse model `m` and write the report and bundle into `outdir`. With `fit` (a fit record, see fit_record.build) `m` must be the model
    that was fitted: the analysis is made at the fitted values and the report gains the section "Fitting to data"."""
    os.makedirs(outdir, exist_ok=True)
    if fit is not None:
        m_fitted = m
        m = FR_REPORT.apply_estimate(m, fit)
    draw(m, os.path.join(outdir, "diagram.png"))
    r = analyse(m)
    if fit is not None:
        r["fit"] = fit
    r["record"] = RP.run_record(m, r)
    if fit is not None:
        r["record"]["fit"] = RP.fit_entry(m_fitted, fit)
    RP.write_record(m, r, outdir, r["record"])
    if fit is not None:
        RP.write_fit_files(m_fitted, fit, outdir)
    open(os.path.join(outdir, "how_to_cite.txt"), "w", encoding="utf-8").write(CITE.how_to_cite_text(m, r["record"], fit))
    figs = simulate_figs(m, r, outdir)
    if fit is not None:
        try:
            r["fit_fig"] = FR_REPORT.figure(m_fitted, fit, outdir)
        except Exception:                                    # a missing picture must not stop the report; the section says nothing about it
            r["fit_fig"] = None
    blocks = build_blocks(m, r, figs, outdir)
    text = _assemble(blocks, "everything")
    open(os.path.join(outdir, "report.md"), "w", encoding="utf-8").write(text)
    parts = []
    for v in ("overview", "epidemiology", "mathematics", "everything"):       # the same analysis, four presentations; Overview is the default
        vt = _assemble(blocks, v)
        vt = vt.replace("# " + _md(m.name) + ": analysis report\n", "", 1)       # the page already carries the title
        parts.append(f'<section class="view" data-view="{v}">' + to_html(vt) + "</section>")
    nav = "".join(f'<button type="button" data-view="{v}">{VIEW_NAMES[v]}</button>' for v in VIEWS) + '<button type="button" id="printbtn">Print or save as PDF</button>'
    html = HTML.format(t=_html.escape(m.name), b="\n".join(parts), nav=nav)
    for f in os.listdir(outdir):
        if f.endswith(".png"):
            b64 = base64.b64encode(open(os.path.join(outdir, f), "rb").read()).decode()
            html = html.replace(f'src="{f}"', f'src="data:image/png;base64,{b64}"')
    open(os.path.join(outdir, "report.html"), "w", encoding="utf-8").write(html)
    try:
        r["pdf_ok"], r["pdf_log"] = TX.export(m, r, figs, outdir)
    except Exception as e:           # LaTeX missing on the host: HTML and .tex still delivered
        r["pdf_ok"], r["pdf_log"] = False, str(e)
    import json
    from .results import results_dict
    with open(os.path.join(outdir, "results.json"), "w", encoding="utf-8") as fh:
        res = results_dict(m, r, r["pdf_ok"])
        if fit is not None:
            res["fit"] = dict(label=fit["label"], label_reasons=fit.get("label_reasons", []), estimate=fit["estimate"], intervals=fit.get("intervals"),
                              loglik=fit["loglik"], hashes=fit["hashes"], fit_record_sha256=fit["fit_record_sha256"], file="fit_record.json")
        json.dump(res, fh, ensure_ascii=False, indent=1, default=str)
    BUNDLE.write_bundle(outdir, r["record"])
    return r
