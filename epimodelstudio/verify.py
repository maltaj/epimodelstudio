"""Independent numerical verification of the symbolic results and of the simulations.

Nothing here re-derives a result with the same method that produced it: symbolic claims are re-evaluated with plain
numerics (eigenvalues, finite differences, residuals) at many random parameter sets, and simulations are repeated with
different integrators. A failed check downgrades the label of the result it covers to NOT DECIDED.
"""
import numpy as np
import sympy as sp
from scipy.integrate import solve_ivp
from . import analysis as A
from . import settings as ST

PASS, FAIL, SKIP = "pass", "FAIL", "skipped"
# which result each check protects
COVERS = {"dfe": "dfe", "R0_spectral": "R0", "threshold": "R0", "hurwitz": "local", "jacobian": "local", "endemic": "endemic"}


def _row(key, name, status, detail, n=0):
    return dict(key=key, name=name, status=status, detail=detail, n=n)


def _sample(m, rng, spread=ST.VERIFY["spread"]):
    """Random parameter set around the baseline; parameters that are proportions in (0,1) stay in (0,1)."""
    out = {}
    for k, v in m.parameters.items():
        v2 = v * float(np.exp(rng.uniform(-spread, spread)))
        out[k] = min(v2, 0.99) if 0 < v < 1 else v2
    return out


def symbolic_checks(m, r, n_sets=ST.VERIFY["n_param_sets"], seed=ST.VERIFY["seed"]):
    with np.errstate(invalid="ignore", divide="ignore"):
        return _symbolic_checks(m, r, n_sets, seed)


def _symbolic_checks(m, r, n_sets, seed):
    rng = np.random.default_rng(seed)
    xs = [m.x[c] for c in m.compartments]
    ps = list(m.p.values())
    args = xs + ps + list(m.tot)
    names = list(m.p)
    ng = r["ngm"]; d = r["dfe"]
    f_rhs = A.lam(args, [m.rhs[c] for c in m.compartments])
    f_dfe = A.lam(args, [sp.sympify(d[m.x[c]]) for c in m.compartments])
    FmV = ng["F"] - ng["V"]
    f_FmV = A.lam(args, FmV)
    f_K = A.lam(args, ng["K"])
    closed_form = ng.get("closed_form", True)
    f_R0 = A.lam(args, ng["R0"])
    use_dets = r["rh_symbolic"]
    f_dets = A.lam(args, list(r["dets"])) if use_dets else None
    f_J = A.lam(args, sp.Matrix([m.rhs[c] for c in m.compartments]).jacobian(xs))
    ee = r.get("ee_sym") or []
    f_ee = [A.lam(args, [sp.sympify(s.get(m.x[c], m.x[c])) for c in m.compartments]) for s in ee]
    inf_idx = [m.compartments.index(c) for c in m.infected]
    init = [m.init[c] for c in m.compartments]

    cnt = {k: dict(n=0, bad=0, worst=0.0, skip=0) for k in COVERS}
    for _ in range(n_sets):
        par = _sample(m, rng)
        pv = [par[k] for k in names]
        tv = [float(m.pvals[t]) for t in m.tot]
        try:
            x0 = np.array(f_dfe(*init, *pv, *tv), dtype=float)
        except Exception:
            for k in cnt: cnt[k]["skip"] += 1
            continue
        if not np.all(np.isfinite(x0)) or np.any(x0 < -1e-12):
            for k in cnt: cnt[k]["skip"] += 1
            continue
        full = (*x0, *pv, *tv)
        scale = max(1.0, float(np.max(np.abs(x0))))
        # 1. DFE really is an equilibrium
        res = np.max(np.abs(np.array(f_rhs(*full), dtype=float))) / scale
        c = cnt["dfe"]; c["n"] += 1; c["worst"] = max(c["worst"], res); c["bad"] += res > ST.VERIFY["dfe_residual_tol"]
        # 2. R0 formula equals the spectral radius of FV^-1 computed numerically
        Kn = np.array(f_K(*full), dtype=float)
        rho = float(np.max(np.abs(np.linalg.eigvals(Kn))))
        R0v = float(f_R0(*full))
        if closed_form:
            err = abs(R0v - rho) / max(1.0, rho)
            c = cnt["R0_spectral"]; c["n"] += 1; c["worst"] = max(c["worst"], err); c["bad"] += err > 1e-8
        else:
            cnt["R0_spectral"]["skip"] += 1
        # 3. threshold theorem: sign(R0-1) = sign of the spectral abscissa of F-V
        ev = np.linalg.eigvals(np.array(f_FmV(*full), dtype=float))
        s_abs = float(np.max(ev.real))
        if abs(rho - 1) > 1e-3 and abs(s_abs) > 1e-10:
            c = cnt["threshold"]; c["n"] += 1; bad = (rho > 1) != (s_abs > 0); c["bad"] += bad
        else:
            cnt["threshold"]["skip"] += 1
        # 4. Routh-Hurwitz verdict equals the eigenvalue verdict
        if use_dets and abs(s_abs) > 1e-8:
            dets = np.array([complex(v).real for v in f_dets(*full)])
            ok_rh = bool(np.all(dets > 0)); ok_eig = bool(s_abs < 0)
            c = cnt["hurwitz"]; c["n"] += 1; c["bad"] += ok_rh != ok_eig
        else:
            cnt["hurwitz"]["skip"] += 1
        # 5. symbolic Jacobian equals a central finite-difference Jacobian
        Js = np.array(f_J(*full), dtype=float)
        Jn = np.zeros_like(Js)
        for j in range(len(x0)):
            h = 1e-6 * max(1.0, abs(x0[j]))
            xp, xm = x0.copy(), x0.copy(); xp[j] += h; xm[j] -= h
            Jn[:, j] = (np.array(f_rhs(*xp, *pv, *tv), dtype=float) - np.array(f_rhs(*xm, *pv, *tv), dtype=float)) / (2 * h)
        err = np.max(np.abs(Js - Jn)) / max(1.0, np.max(np.abs(Js)))
        c = cnt["jacobian"]; c["n"] += 1; c["worst"] = max(c["worst"], err); c["bad"] += err > ST.VERIFY["jacobian_tol"]
        # 6. symbolic endemic equilibria are equilibria (only those with all components positive are compared)
        for fe in f_ee:
            try:
                xe = np.array(fe(*init, *pv, *tv), dtype=complex)
            except Exception:
                continue
            if np.max(np.abs(xe.imag)) > 1e-9 or not np.all(np.isfinite(xe.real)): continue
            xe = xe.real
            if np.any(xe[inf_idx] <= 1e-12): continue
            res = np.max(np.abs(np.array(f_rhs(*xe, *pv, *tv), dtype=float))) / max(1.0, np.max(np.abs(xe)))
            c = cnt["endemic"]; c["n"] += 1; c["worst"] = max(c["worst"], res); c["bad"] += res > 1e-7
    names_ = {"dfe": "Disease-free point is an equilibrium (vector field = 0)",
              "R0_spectral": "R0 formula = spectral radius of $FV^{-1}$",
              "threshold": "Threshold theorem: sign$(R_0-1)$ = sign of largest real part of eig$(F-V)$",
              "hurwitz": "Routh–Hurwitz verdict = eigenvalue verdict",
              "jacobian": "Symbolic Jacobian = finite-difference Jacobian",
              "endemic": "Symbolic endemic equilibrium has zero vector field"}
    rows = []
    for k, c in cnt.items():
        if c["n"] == 0:
            why = {"R0_spectral": "R0 has no closed form (it is already evaluated numerically)",
                   "hurwitz": "numeric Routh–Hurwitz was used (no symbolic claim to check)",
                   "endemic": "no positive symbolic endemic equilibrium at the sampled parameters"}.get(k, "no valid sample")
            rows.append(_row(k, names_[k], SKIP, why))
        else:
            st = PASS if c["bad"] == 0 else FAIL
            extra = f", worst residual {c['worst']:.1e}" if c["worst"] else ""
            rows.append(_row(k, names_[k], st, f"{c['n'] - c['bad']}/{c['n']} random parameter sets agree{extra}", c["n"]))
    return rows


def simulation_checks(m, t_end=None):
    """Positivity, mass conservation, solver agreement, stiffness. Returns (rows, info)."""
    t_end = t_end or m.t_end
    xs, fun = A.lam_rhs(m)
    y0 = [m.init[c] for c in m.compartments]
    te = np.linspace(0, t_end, ST.VERIFY["points"])
    # stiffness first: an explicit solver on a stiff system takes millions of steps, so it is left out in that case
    y_ref = None
    ratios = []
    for pt in (np.array(y0, dtype=float),):
        ev = np.abs(np.linalg.eigvals(A.jac_num(m, pt)).real)
        ev = ev[ev > 1e-10 * max(ev.max(), 1e-300)] if ev.max() > 0 else ev
        if len(ev) > 1: ratios.append(float(ev.max() / ev.min()))
    runs = {}
    s0 = solve_ivp(fun, (0, t_end), y0, method="LSODA", t_eval=te, rtol=ST.VERIFY["solver_tols"]["LSODA"][0], atol=ST.VERIFY["solver_tols"]["LSODA"][1])
    if s0.success:
        runs["LSODA"] = s0.y
        for pt in (s0.y[:, -1],):
            ev = np.abs(np.linalg.eigvals(A.jac_num(m, pt)).real)
            ev = ev[ev > 1e-10 * max(ev.max(), 1e-300)] if ev.max() > 0 else ev
            if len(ev) > 1: ratios.append(float(ev.max() / ev.min()))
    ratio = max(ratios) if ratios else 1.0
    stiff = ratio > ST.VERIFY["stiffness_threshold"]
    pair = ST.VERIFY["solver_pair_stiff" if stiff else "solver_pair_nonstiff"][1:]
    others = [(k, *ST.VERIFY["solver_tols"][k]) for k in pair]
    for meth, rt, at in others:
        s = solve_ivp(fun, (0, t_end), y0, method=meth, t_eval=te, rtol=rt, atol=at)
        if s.success: runs[meth] = s.y
    rows = []
    y = runs.get("LSODA")
    if y is None:
        return [_row("sim", "Simulation", FAIL, "integration failed")], {}
    scale = max(1.0, float(np.max(np.abs(y))))
    # positivity
    mn = float(y.min())
    rows.append(_row("positivity", "Trajectories stay non-negative", PASS if mn > -1e-8 * scale else FAIL,
                     f"minimum value {mn:.2e}"))
    # conservation (closed models) or boundedness
    N = y.sum(axis=0)
    dN = sp.simplify(sum(m.rhs.values()))
    if dN == 0:
        dev = float(np.max(np.abs(N - N[0])) / N[0])
        rows.append(_row("mass", "Closed model: total population conserved", PASS if dev < 1e-7 else FAIL,
                         f"max relative drift {dev:.1e}"))
    else:
        # balance: N(t) - N(0) must equal the integral of dN/dt along the trajectory
        f_dN = A.lam(xs + list(m.p.values()), dN)
        pv = [m.parameters[k] for k in m.p]
        # integrate dN/dt along the trajectory as an extra state (a trapezoid sum on the output grid is wrong for fast transients)
        def aug(t, u):
            d = np.asarray(fun(t, u[:-1]), dtype=float)
            return np.append(d, d.sum())               # dN/dt is the sum of the compartments' rates
        rt, at = ST.VERIFY["solver_tols"]["LSODA"]
        sa = solve_ivp(aug, (0, t_end), list(y0) + [0.0], method="LSODA", t_eval=te, rtol=rt, atol=at)
        if sa.success:
            integ = sa.y[-1]
            err = float(np.max(np.abs(N - N[0] - integ)) / max(1.0, np.max(np.abs(N))))
            rows.append(_row("mass", "Open model: $N(t)-N(0)=\\int dN/dt\\,dt$ (flow accounting balances)",
                             PASS if err < 5e-3 else FAIL, f"max relative imbalance {err:.1e} (integrated along the trajectory)"))
        else:
            rows.append(_row("mass", "Open model: $N(t)-N(0)=\\int dN/dt\\,dt$ (flow accounting balances)", SKIP, "the extra integration did not finish"))
    # solver agreement
    sc = np.maximum(np.max(np.abs(y), axis=1), 1e-12)[:, None]
    diffs = {k: float(np.max(np.abs(v - y) / sc)) for k, v in runs.items() if k != "LSODA"}
    worst = max(diffs.values()) if diffs else 0.0
    rows.append(_row("solvers", "Independent integrators agree (LSODA, Radau, and BDF or DOP853)",
                     PASS if len(runs) == 3 and worst < ST.VERIFY["solver_agreement_tol"] else (FAIL if worst >= ST.VERIFY["solver_agreement_tol"] else SKIP),
                     "max relative difference " + ", ".join(f"{k} {v:.1e}" for k, v in diffs.items())
                     if diffs else "only one solver converged"))
    info = {}
    info["stiffness_ratio"] = ratio
    rows.append(_row("stiffness", "Stiffness of the system", PASS,
                     f"time-scale ratio {ratio:.1e}: " + ("stiff, implicit methods are appropriate (LSODA switches automatically)" if ratio > ST.VERIFY["stiffness_threshold"]
                                                          else "not stiff")))
    return rows, info


def run_all(m, r):
    rows = symbolic_checks(m, r)
    srows, info = simulation_checks(m)
    allrows = rows + srows
    failed = {COVERS[x["key"]] for x in rows if x["status"] == FAIL and x["key"] in COVERS}
    return dict(rows=allrows, failed=failed, info=info, any_fail=any(x["status"] == FAIL for x in allrows))


def status(r, key, default):
    """Label for a result: downgraded to NOT DECIDED if a covering check failed."""
    return A.NODEC if key in r.get("verif", {}).get("failed", set()) else default


def sens_label(r):
    """Label of the R0 sensitivity indices: derived only if R0 itself is derived and no covering check failed."""
    numeric = any(getattr(v[0], "name", None) == "\\text{(numeric)}" for v in r.get("sens", {}).values())
    return A.DERIVED if (A.r0_exact(r["ngm"]) and not numeric and status(r, "R0", A.DERIVED) == A.DERIVED) else A.NUM
