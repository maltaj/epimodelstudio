"""One-page summary shown before the derivations: the verdicts a reader needs, each with its trust label."""
import numpy as np
from . import analysis as A
from . import verify as V


def summary(m, r):
    """List of (item, statement, label). Pure function of the analysis dict r."""
    ng = r["ngm"]; R0 = r["R0num"]
    rows = []
    ctrl = " (control number $R_c$ at the initial state: the disease-free state is a continuum)" if r.get("free") else ""
    lab = V.status(r, "R0", A.DERIVED if A.r0_exact(ng) else A.NUM)
    if ng.get("zero"):
        rows.append(("Basic reproduction number", "$R_0=0$: no invasion from a small outbreak (nonlinear incidence); $R_0$ is not the threshold here", lab))
    else:
        rows.append(("Basic reproduction number", f"$R_0 \\approx {R0:.4g}$" + ctrl, lab))
    stable = bool(np.all(r["eig_FmV"].real < 0))
    if r.get("free"):
        rows.append(("Disease-free equilibrium", "continuum of equilibria; invasion is governed by $R_c$: "
                     + ("the infection **cannot invade**" if R0 < 1 else "the infection **can invade**"), V.status(r, "local", A.NUM)))
    else:
        rows.append(("Disease-free equilibrium", ("**locally asymptotically stable**" if stable else "**unstable**")
                     + (" ($R_0<1$)" if R0 < 1 else " ($R_0>1$)"),
                     V.status(r, "local", A.DERIVED if r["rh_symbolic"] else A.NUM)))
    if r.get("bb", {}).get("ok") and r["bb"].get("backward"):
        i, t, l = rows[-1]
        rows[-1] = (i, t + " — **local only**: a stable endemic state coexists with it (bistability), so it is not globally stable", l)
    inf_idx = [m.compartments.index(c) for c in m.infected]
    persists = float(np.sum(r["ee_num"][inf_idx])) > 1e-6
    if persists and r.get("ee_sym"):
        rows.append(("Endemic equilibrium", "exists (closed form in the report); the infection persists from the initial state",
                     V.status(r, "endemic", r.get("ee_status", A.NUM))))
    elif persists:
        rows.append(("Endemic equilibrium", "found numerically; the infection persists from the initial state", A.NUM))
    else:
        rows.append(("Endemic equilibrium", "the infection dies out from the initial state", A.NUM))
    if r.get("ee_stab"):
        txt = "; ".join(f"$E^*_{k}$ " + ("stable" if e["stable"] else "unstable") + (" (oscillatory)" if e["oscillatory"] else "")
                        for k, e in enumerate(r["ee_stab"], 1))
        rows.append(("Endemic equilibria at these parameters", txt, A.NUM))
    for h in r.get("hopf", []):
        rows.append(("Hopf candidate", f"${_p(h['param'])}\\approx {h['value']:.5g}$, frequency $\\omega\\approx {h['frequency']:.3g}$ — oscillations possible near this value", A.NUM))
    bb = r.get("bb", {})
    if bb.get("ok"):
        rows.append(("Bifurcation at $R_0=1$", f"**{bb['classification']}**"
                     + (" — lowering $R_0$ just below 1 may not eliminate the disease" if bb.get("backward") else ""),
                     A.NUM if bb["assumptions_ok"] else A.NODEC))
    else:
        rows.append(("Bifurcation at $R_0=1$", "not decided: " + str(bb.get("reason", "n/a")).rstrip("."), A.NODEC))
    top = sorted(r["sens"].items(), key=lambda kv: -abs(kv[1][1]))[:3]
    if top:
        rows.append(("Most influential parameters for $R_0$",
                     ", ".join(f"${_p(k)}$ ({v[1]:+.2f})" for k, v in top) + " (normalised sensitivity index)", V.sens_label(r)))
    for x in r.get("metrics", {}).get("rows", []):
        rows.append((x["name"], x["text"], x["label"]))
    vr = r.get("verif")
    if vr:
        ok = sum(x["status"] == V.PASS for x in vr["rows"]); tot = sum(x["status"] != V.SKIP for x in vr["rows"])
        rows.append(("Independent verification", f"{ok} of {tot} automatic cross-checks passed"
                     + ("" if not vr["any_fail"] else " — **some failed; affected results are downgraded**"),
                     A.NUM if not vr["any_fail"] else A.NODEC))
    return rows


def _p(name):
    import sympy as sp
    return sp.latex(sp.Symbol(name))
