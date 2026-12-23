"""LaTeX report: numbered equations, theorem/proof environments, bibliography, compiled with latexmk."""
import os, shutil, subprocess, zipfile
from . import units as U
from . import plain as PL
from . import glossary as G
import numpy as np
import sympy as sp
from . import analysis as A
from . import verify as V
from . import repro as RP
from . import cite as CITE
from .summary import summary as make_summary
from . import fit_report as FRR

L = sp.latex
def P(name): return sp.latex(sp.Symbol(name))
_ESC = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "_": r"\_", "#": r"\#", "$": r"\$", "<": r"$<$", ">": r"$>$",
        "{": r"\{", "}": r"\}", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}
def esc(s):
    """Escape text for LaTeX in one pass: every special character, no double escaping (units such as 1/(person^2*time) included)."""
    return "".join(_ESC.get(c, c) for c in str(s))
def esc_mixed(s):
    """Escape text but leave $...$ math segments untouched."""
    parts = s.split("$")
    return "$".join(p if i % 2 else esc(p) for i, p in enumerate(parts))
_GL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "_": r"\_", "#": r"\#", "$": r"\$", "{": r"\{", "}": r"\}",
       "^": r"\textasciicircum{}", "~": r"\textasciitilde{}", "<": r"\textless{}", ">": r"\textgreater{}"}
def esc_gl(s):
    """Escape glossary text for LaTeX in one pass (every special character, no double escaping)."""
    return "".join(_GL.get(c, c) for c in s)
def tag(s): return r"\textsc{[" + s.lower() + "]}"
def cx(z): return f"{z.real:.4g}" + (f"{z.imag:+.3g}i" if abs(z.imag) > 1e-12 else "")

PRE = r"""\documentclass[11pt]{article}
\usepackage[a4paper,margin=2.3cm]{geometry}
\usepackage[T1]{fontenc}\usepackage{amsmath,amssymb,amsthm,mathtools,graphicx,booktabs,hyperref,float}
\newtheorem{theorem}{Theorem}\newtheorem{lemma}{Lemma}\theoremstyle{remark}\newtheorem{remark}{Remark}
\allowdisplaybreaks
\setlength{\emergencystretch}{3em}
\hypersetup{colorlinks=true,linkcolor=blue,citecolor=blue}
"""

BIB = r"""\begin{thebibliography}{9}
\bibitem{vdDW} P.~van den Driessche and J.~Watmough, Reproduction numbers and sub-threshold endemic equilibria for compartmental models of disease transmission, \emph{Math.\ Biosci.}\ 180 (2002) 29--48.
\bibitem{DHM} O.~Diekmann, J.A.P.~Heesterbeek and J.A.J.~Metz, On the definition and the computation of the basic reproduction ratio $R_0$ in models for infectious diseases in heterogeneous populations, \emph{J.\ Math.\ Biol.}\ 28 (1990) 365--382.
\bibitem{CCS} C.~Castillo-Chavez and B.~Song, Dynamical models of tuberculosis and their applications, \emph{Math.\ Biosci.\ Eng.}\ 1 (2004) 361--404.
\bibitem{KW} A.~Korobeinikov and G.C.~Wake, Lyapunov functions and global stability for SIR, SIRS and SIS epidemiological models, \emph{Appl.\ Math.\ Lett.}\ 15 (2002) 955--960.
\end{thebibliography}
"""


def build_tex(m, r, figs):
    n = len(m.compartments); R0 = r["ngm"]["R0"]; ng = r["ngm"]; bb = r.get("bb", {})
    T = [PRE, rf"\title{{{esc(m.name)}: automated analysis report}}\author{{Epidemic Model Studio}}\date{{\today}}",
         r"\begin{document}\maketitle",
         r"\noindent Every result carries a label: \textsc{[derived]} (derived symbolically), \textsc{[checked numerically]} "
         r"(evaluated at the given parameter values) or \textsc{[not decided]}. Numerical evidence is never presented as proof.", ""]
    _fit = r.get("fit")
    if _fit:
        T.insert(-1, FRR.tex_text(FRR.NOTE.replace("`", "")))
    _pl = PL.plain(m, r)
    T.append(r"\section*{What this analysis says}")
    T.append(esc(_pl["headline"]) + " " + tag(_pl["headline_label"]))
    T.append(r"\begin{itemize}" + "".join(r"\item " + esc(p["text"]) + " " + tag(p["label"]) for p in _pl["points"]) + r"\end{itemize}")
    T.append(esc(_pl["trust"]))
    if _fit:
        T.append(FRR.tex_text(FRR.plain_statement(_fit)))
    if _pl["cautions"]:
        T.append(r"\subsection*{Read with care}\begin{itemize}" + "".join(r"\item " + esc(c) for c in _pl["cautions"]) + r"\end{itemize}")
    T.append(r"\section*{Summary}")
    T.append(r"\begin{center}\renewcommand{\arraystretch}{1.35}\begin{tabular}{@{}p{3.4cm}p{7.6cm}p{3.3cm}@{}}\toprule Result & Finding & Status\\\midrule " +
             r"\\ ".join(f"{esc_mixed(i)} & {esc_mixed(t.replace('**', ''))} & {tag(l)}" for i, t, l in make_summary(m, r)) +
             r"\\\bottomrule\end{tabular}\end{center}")
    T.append(r"\noindent Derivations and proofs follow. \clearpage")
    T.append(r"\section{Model}")
    T.append(r"\begin{figure}[H]\centering\includegraphics[width=\linewidth]{diagram.png}\caption{Compartment diagram. Red boxes are infected compartments; dashed arrows are new infections.}\end{figure}")
    if U.has_unit_info(m):
        T.append(r"Time unit: \textbf{" + esc(m.time_unit if m.time_unit != "unspecified" else "not declared") + r"}. Population unit: \textbf{" +
                 esc(U.population_label(m) if m.pop_unit != "unspecified" else "not declared") + r"}.")
        T.append(r"\begin{table}[H]\centering\small\begin{tabular}{@{}lp{3.6cm}rp{2.2cm}p{4.2cm}@{}}\toprule Parameter & Meaning & Value & Unit & As entered / range / source\\\midrule " +
                 r"\\ ".join(f"${P(x['name'])}$ & {esc(x['label'])} & {x['value']:g} & {esc(x['unit'])} & " +
                             esc("; ".join(p for p in (x['entered'], ("range " + x['range']) if x['range'] else "", x['source']) if p))
                             for x in U.param_rows(m)) + r"\\\bottomrule\end{tabular}\caption{Parameters, with units where declared.}\end{table}")
    else:
        T.append(r"\begin{table}[H]\centering\begin{tabular}{ll}\toprule Parameter & Value\\\midrule " +
                 r"\\ ".join(f"${P(k)}$ & {v}" for k, v in m.parameters.items()) + r"\\\bottomrule\end{tabular}\caption{Parameter values used.}\end{table}")
    T.append(r"\section{Governing equations}")
    T.append(r"\begin{align}" + r"\\ ".join(rf"\frac{{d{c}}}{{dt}} &= {L(m.display_rhs(c))}\label{{eq:{c}}}" for c in m.compartments) + r"\end{align}")
    # well-posedness
    T.append(r"\section{Well-posedness} " + tag(r["wp"]["status"]))
    T.append(r"\begin{lemma}[Positivity and boundedness] Solutions starting in $\mathbb{R}^n_{\ge0}$ remain non-negative and bounded.\end{lemma}")
    T.append(r"\begin{proof} On each face $x_i=0$ the vector field must point inward:")
    T.append(r"\begin{align*}" + r"\\ ".join(
        rf"\left.\frac{{d{c}}}{{dt}}\right|_{{{c}=0}} &= {L(sp.simplify(m.rhs[c].subs(m.x[c], 0)))} \ge 0" for c in m.compartments) + r"\end{align*}")
    T.append(rf"Summing, $N=\sum x_i$ satisfies $\dfrac{{dN}}{{dt}}={L(r['wp']['dN'])}$. " +
             ("The population is closed, so $N(t)\\equiv N(0)$." if r["wp"]["closed"] else
              r"Every loss term is proportional to a compartment, so $dN/dt\le \text{inflow}-\mu_{\min}N$ and the comparison theorem bounds $N$.") + r"\end{proof}")
    # DFE
    d = r["dfe"]
    T.append(r"\section{Disease-free equilibrium} " + tag(V.status(r, "dfe", A.DERIVED)))
    T.append(r"Setting the infected compartments (" + ", ".join(m.infected) + r") to zero and solving the remaining equations gives")
    T.append(r"\begin{equation}E_0=\left(" + ", ".join(L(d[m.x[c]]) for c in m.compartments) + r"\right).\label{eq:DFE}\end{equation}")
    if r["free"]:
        T.append(r"The DFE is a continuum of equilibria; the formulas below give the \emph{control} reproduction number $R_c$ at the initial state.")
    # R0
    T.append(r"\section{Reproduction number} " + tag(V.status(r, "R0", A.DERIVED if A.r0_exact(ng) else A.NUM)))
    T.append(r"\begin{theorem}[van den Driessche \& Watmough \cite{vdDW}] Write the infected subsystem as $\dot x=\mathcal F-\mathcal V$, where $\mathcal F$ collects new infections "
             r"and $\mathcal V$ all other transitions. With $F=D\mathcal F(E_0)$, $V=D\mathcal V(E_0)$ and $R_0=\rho(FV^{-1})$: $E_0$ is locally asymptotically stable if $R_0<1$ and unstable if $R_0>1$.\end{theorem}")
    if ng.get("simplify_timeout"):
        T.append(r"\begin{align}F&=" + L(ng["F"]) + r",& V&=" + L(ng["V"]) + r"\label{eq:FV}\end{align}")
        T.append(r"Simplifying $F$, $V$ and $FV^{-1}$ symbolically did not finish within the time limit: $F$ and $V$ are shown as computed, and $FV^{-1}$ is not written out.")
    else:
        T.append(r"\begin{align}F&=" + L(ng["F"]) + r",& V&=" + L(ng["V"]) + r"\label{eq:FV}\\ FV^{-1}&=" + L(ng["K"]) + r"\label{eq:K}\end{align}")
    if ng.get("closed_form", True):
        T.append(r"\begin{equation}R_0=" + L(R0) + rf"\approx {r['R0num']:.4f}.\label{{eq:R0}}\end{{equation}}")
    else:
        T.append(r"No closed form for the spectral radius was found within the time limit; $R_0=\rho(FV^{-1})$ is evaluated numerically: "
                 rf"\begin{{equation}}R_0\approx {r['R0num']:.4f}.\label{{eq:R0}}\end{{equation}} " + tag(A.NUM))
    # local stability
    T.append(r"\section{Local stability of the disease-free equilibrium}")
    T.append(r"\begin{theorem}[Routh--Hurwitz] All roots of $\lambda^n+a_1\lambda^{n-1}+\dots+a_n$ have negative real part if and only if the Hurwitz determinants satisfy $\Delta_k>0$ for $k=1,\dots,n$.\end{theorem}")
    T.append(r"The infected subsystem has matrix $F-V$ with characteristic polynomial" + ("" if r["rh_symbolic"] else (r" (dimension $>4$: " if r.get("rh_reason") != "time limit" else r" (the symbolic computation exceeded its time limit: ") + r"coefficients and determinants are evaluated numerically at the stated parameters, not symbolically)"))
    T.append(r"\begin{equation}p(\lambda)=" + L(r["P"].as_expr()) + r"\label{eq:charpoly}\end{equation}")
    T.append(r"\begin{align*}" + r"\\ ".join(rf"\Delta_{{{k+1}}} &= {L(dd)} \quad(\text{{numerically }}{r['rh_num'][k]:.5g})" for k, dd in enumerate(r["dets"])) + r"\end{align*}")
    stable = all(x > 0 for x in r["rh_num"]) and np.all(r["eig_FmV"].real < 0)
    T.append(rf"At these parameters the eigenvalues of $F-V$ are {', '.join('$'+cx(z)+'$' for z in r['eig_FmV'])}; the infected subsystem is \textbf{{{'stable' if stable else 'unstable'}}}, "
             rf"consistent with $R_0{'<' if r['R0num']<1 else '>'}1$. " + tag(A.DERIVED if r["rh_symbolic"] else A.NUM))
    T.append(r"\par Full Jacobian at $E_0$, numerical eigenvalues: " + ", ".join(f"${cx(z)}$" for z in r["J_dfe_eig"]) + ". " + tag(A.NUM))
    # EE
    T.append(r"\section{Endemic equilibrium}")
    ee = r["ee_num"]; ii = [m.compartments.index(c) for c in m.infected]
    if ee[ii].sum() < 1e-6:
        T.append(r"Starting from the given initial state the infection dies out: the simulation converges to the disease-free state. " + (r"Other (endemic) equilibria may still exist for these parameters; see the bifurcation section below. " if r.get("bb", {}).get("backward") else r"No endemic equilibrium is reached. ") + tag(A.NUM))
    elif r["ee_sym"]:
        for s in r["ee_sym"]:
            T.append(r"\begin{align}" + r"\\ ".join(rf"{c}^*&={L(s.get(m.x[c], m.x[c]))}" for c in m.compartments) + r"\label{eq:EE}\end{align}")
        s0 = r["ee_sym"][0]; Rm1 = R0 - 1; ks, ok = [], True
        for c in m.compartments:
            v = s0.get(m.x[c], m.x[c])
            if c in m.infected or sp.simplify(v.subs(m.x[m.infected[0]], 0)) != v:
                k = sp.simplify(v / Rm1)
                if k.is_positive: ks.append((c, k))
                else: ok = False
        if ok and ks:
            T.append(r"\begin{theorem}The endemic equilibrium exists in the positive orthant if and only if $R_0>1$.\end{theorem}")
            T.append(r"\begin{proof} Each disease-related component factors as $x_i^*=k_i(R_0-1)$ with " + ", ".join(rf"$k_{{{c}}}={L(k)}>0$" for c, k in ks) + r".\end{proof} " + tag(A.DERIVED))
        else:
            T.append(r"The sign pattern could not be reduced to a single threshold symbolically. " + tag(A.NODEC))
    else:
        T.append(r"No closed form was found within the time limit. " + tag(A.NODEC))
    T.append(r"\par Long-run state (integration plus root refinement): $(" + ", ".join(f"{v:.5g}" for v in ee) + rf")$, residual ${r['ee_res']:.1e}$. " + tag(A.NUM))
    # bifurcation
    T.append(r"\section{Forward or backward bifurcation at $R_0=1$}")
    if bb.get("ok"):
        k = P(bb["param"])
        T.append(r"\begin{theorem}[Castillo-Chavez \& Song \cite{CCS}, Thm.~4.1] Let $" + k + r"^*$ solve $R_0=1$, and let $w,v$ be right and left null vectors of the Jacobian at $(E_0," + k + r"^*)$ "
                 r"with $v\cdot w=1$, $w>0$ on infected compartments, all other eigenvalues having negative real part. With "
                 r"\begin{equation}a=\sum_{k,i,j}v_kw_iw_j\frac{\partial^2f_k}{\partial x_i\partial x_j},\qquad b=\sum_{k,i}v_kw_i\frac{\partial^2f_k}{\partial x_i\partial " + k + r"}\label{eq:ab}\end{equation} "
                 r"and $b>0$: $a<0$ gives a forward bifurcation, $a>0$ a backward bifurcation (stable endemic state coexisting with a stable DFE for $R_0<1$).\end{theorem}")
        T.append(rf"Here ${k}^*={L(bb['crit_sym'])}\approx{bb['crit']:.5g}$, $a={bb['a']:.5g}$, $b={bb['b']:.5g}$. Remaining eigenvalues have negative real part: "
                 rf"\textbf{{{bb['assumptions_ok']}}}. \textbf{{Verdict: {esc(bb['classification'])}.}} " + tag(A.NUM) +
                 r" (The theorem is rigorous; $a,b$ are evaluated numerically at the stated parameters.)")
        if "bif" in figs:
            T.append(r"\begin{figure}[H]\centering\includegraphics[width=.75\linewidth]{bifurcation.png}\caption{Numerical bifurcation diagram: infected fraction at each equilibrium versus $R_0$.}\end{figure}")
    else:
        T.append(r"Not applicable or not decided: " + esc(bb.get("reason", "n/a")) + " " + tag(A.NODEC))
    # sensitivity
    T.append(r"\section{Sensitivity of $R_0$}")
    T.append(r"Normalised forward sensitivity index $\Upsilon_p=\frac{\partial R_0}{\partial p}\frac{p}{R_0}$ " + tag(V.sens_label(r)) + r".")
    T.append(r"\begin{table}[H]\centering\begin{tabular}{lll}\toprule Parameter & $\Upsilon_p$ & Value\\\midrule " +
             r"\\ ".join(f"${P(k)}$ & ${L(ds)}$ & {dn:+.3f}" for k, (ds, dn) in r["sens"].items()) + r"\\\bottomrule\end{tabular}\end{table}")
    # simulation
    T.append(r"\section{Simulation}")
    for key, cap in [("timeseries", "Time series."), ("phase", "Phase portrait."), ("sweep", "Parameter sweep."), ("sens", "Sensitivity indices.")]:
        if key in figs:
            T.append(rf"\begin{{figure}}[H]\centering\includegraphics[width=.8\linewidth]{{{os.path.basename(figs[key])}}}\caption{{{cap}}}\end{{figure}}")
    T.append(r"\section{Outcome measures}")
    T.append(r"The numbers a reader usually asks for first. Each states the conditions under which it means what it says and has been re-checked independently.")
    for x in r["metrics"]["rows"]:
        T.append(r"\paragraph{" + esc(x["name"]) + r"} " + tag(x["label"]) + r" " + esc_mixed(x["text"].replace("**", "")))
        if x["conditions"]:
            T.append(r"\begin{itemize}\small" + "".join(r"\item " + esc_mixed(c) for c in x["conditions"]) + r"\end{itemize}")
        if x["checks"]:
            T.append(r"\noindent\textit{Cross-check:} " + " ".join({"pass": r"\textbf{pass}", "FAIL": r"\textbf{FAILED}", "skipped": "skipped"}[c["status"]] + ": " + esc_mixed(c["name"]) + ". " + esc_mixed(c["detail"]) for c in x["checks"]))
    if _fit:
        T.append(FRR.section_tex(_fit, tag, r.get("fit_fig")))
    used = G.entries(PL.plain(m, r)["terms"] + (FRR.GLOSSARY_IDS if _fit else []))
    T.append(r"\appendix\section{Terms used in this report}")
    T.append(r"Plain-language definitions of the terms this report relies on, with an example, the formal statement and a source for each.")
    T.append(r"\begin{description}" + "".join(
        r"\item[" + esc_gl(e["term"]) + r".] " + esc_gl(e["short"]) + r" \emph{Example:} " + esc_gl(e["example"]) +
        r" \emph{Formally:} \texttt{" + esc_gl(e["formal"]) + r"} \emph{Source:} " + esc_gl(e["refs"][0]) + "." for e in used) + r"\end{description}")
    T.append(r"\section{Reproducibility}")
    T.append(r"Everything needed to repeat this analysis exactly. The model is stored in \texttt{model.json} and the settings in \texttt{run\_record.json} "
             r"(both included in the bundle). Rerun with \texttt{python -m epimodelstudio reproduce <folder>}; it recomputes the results and compares them with the digest below.")
    def _v(k, v):
        if "SHA" in k: return r"\texttt{\footnotesize " + v[:32] + r"}\newline\texttt{\footnotesize " + v[32:] + "}"
        return esc(v)
    T.append(r"\begin{itemize}" + "".join(r"\item \textbf{" + esc(k) + r":} " + _v(k, v) for k, v in RP.appendix_items(r["record"])) + r"\end{itemize}")
    T.append(r"\section{How to cite and methods text}")
    T.append(r"Citation for this analysis (it names the tool, its version and the exact model): " + esc(CITE.citation(m, r["record"])))
    T.append(r"\par\medskip Methods paragraph, to be edited to fit the paper: " + esc(CITE.methods_paragraph(m, r["record"], r.get("fit")).replace("`", "")))
    T.append(r"\par\medskip The same text, with BibTeX and the references, is in \texttt{how\_to\_cite.txt} in the bundle.")
    T.append(r"\section{Model checks}")
    if m.warnings or getattr(m, "dfe_notes", []):
        T.append(r"The model definition passed validation (no errors), but the following structures are suspicious:\begin{itemize}" +
                 "".join(r"\item " + esc(w) for w in list(m.warnings) + list(getattr(m, "dfe_notes", []))) + r"\end{itemize}")
    else:
        T.append(r"The model definition passed all validation checks: names, rates (non-negative, vanishing when a compartment is empty), connectivity, infection flags and initial values. No warnings.")
    T.append(r"\section{Computational verification}")
    T.append(r"Independent checks run automatically: symbolic results are re-evaluated with plain numerics at random parameter sets around the "
             r"given values, and simulations are repeated with different integrators. A failed check downgrades the label of the result it covers to "
             r"\textsc{[not decided]}.")
    T.append(r"\begin{itemize}" + "".join(
        r"\item " + {"pass": r"\textbf{pass}", "FAIL": r"\textbf{FAILED}", "skipped": "skipped"}[x["status"]] + ": " + esc_mixed(x["name"]) + ". " + esc(x["detail"])
        for x in r["verif"]["rows"]) + r"\end{itemize}")
    from . import literature as LIT
    lit = LIT.section_text(m, r["R0num"])
    if lit:
        src, rows = lit
        T.append(r"\section{Results stated in the source (not reproduced by this tool)}")
        T.append(esc("The equations of this model are those of " + src + ". The paper states the results below; they are the authors' claims, not results of this tool, "
                     "and carry no derived, checked numerically or not decided label. They hold only while the model keeps the paper's equations and the paper's "
                     "conditions are met; the conditions were checked at the current values."))
        T.append(r"\begin{itemize}" + "".join(
            r"\item \textbf{" + esc(w) + r":} " + esc(res) + (". Conditions (met): " if ok else " does not apply at these values; not met: ") + esc(c) + "."
            for w, res, c, ok in rows) + r"\end{itemize}")
    T.append(BIB + r"\end{document}")
    return "\n".join(T)


def compile_pdf(outdir):
    try:
        r = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "report.tex"], cwd=outdir,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    except FileNotFoundError:
        return False, "LaTeX (latexmk) is not installed, so no PDF was built. The HTML report and the .tex source are complete."
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"The PDF could not be built ({type(e).__name__}). The HTML report and the .tex source are complete."
    return r.returncode == 0, r.stdout[-1500:]


def export(m, r, figs, outdir):
    tex = build_tex(m, r, figs)
    open(os.path.join(outdir, "report.tex"), "w", encoding="utf-8").write(tex)
    ok, log = compile_pdf(outdir)
    with zipfile.ZipFile(os.path.join(outdir, "latex_bundle.zip"), "w") as z:
        z.write(os.path.join(outdir, "report.tex"), "report.tex")
        for f in os.listdir(outdir):
            if f.endswith(".png") or f in ("model.json", "run_record.json", "model_before_fit.json", "fit_record.json"): z.write(os.path.join(outdir, f), f)
    return ok, log
