"""Backward-bifurcation analysis at R0 = 1 (Castillo-Chavez & Song 2004, Theorem 4.1) + numerical bifurcation diagram."""
import numpy as np
from . import settings as ST
import sympy as sp
from scipy.optimize import fsolve
from . import analysis as A


def _bif_param(m, R0, name=None):
    cands = [name] if name else ([m.sweep] if m.sweep else [])
    cands += [k for k in m.p if m.p[k] in R0.free_symbols and any(
        m.p[k] in e.free_symbols for f, e in zip(m.flows, m.fluxes) if f.infection)]
    for k in cands:
        if k is None or A.has_rho(R0): continue
        sols = sp.solve(sp.Eq(R0, 1), m.p[k])
        sols = [s for s in sols if s.is_real is not False]
        if sols:
            return k, sols[0]
    return None, None


def coefficients(m, d_sym, R0, name=None):
    """Return dict with bifurcation parameter, critical value, a, b, other eigenvalues and classification."""
    k, pstar = _bif_param(m, R0, name)
    if k is None:
        return dict(ok=False, reason="No transmission parameter could be solved from R0 = 1.")
    xs = [m.x[c] for c in m.compartments]
    f = [m.rhs[c] for c in m.compartments]
    pk = m.p[k]
    sub = {pp: v for pp, v in m.pvals.items() if pp != pk}
    pstar_n = float(sp.N(pstar.subs(sub)))
    sub_all = {**sub, pk: pstar_n}
    x0 = []
    for c in m.compartments:
        e = sp.sympify(d_sym[m.x[c]])
        if e.free_symbols & set(xs):                      # continuum of DFEs: not a transcritical point
            return dict(ok=False, reason="DFE is not isolated (continuum of equilibria); theorem does not apply.")
        x0.append(float(sp.N(e.subs(sub_all))))
    pt = {**sub_all, **dict(zip(xs, x0))}
    J = np.array(sp.Matrix(f).jacobian(xs).subs(pt).evalf(), dtype=float)
    ev, W = np.linalg.eig(J)
    i0 = int(np.argmin(np.abs(ev)))
    if abs(ev[i0]) > 1e-7 * max(1.0, np.max(np.abs(ev))):
        return dict(ok=False, reason=f"Jacobian at (DFE, critical value) has no zero eigenvalue (closest {ev[i0]:.2e}).")
    others = np.delete(ev, i0)
    w = np.real(W[:, i0])
    infi = [m.compartments.index(c) for c in m.infected]
    if w[infi].sum() < 0: w = -w
    evl, V = np.linalg.eig(J.T); j0 = int(np.argmin(np.abs(evl))); v = np.real(V[:, j0])
    if abs(v @ w) < 1e-12 * max(1.0, np.linalg.norm(v) * np.linalg.norm(w)):
        return dict(ok=False, reason="The zero eigenvalue at the critical value is not simple (for example a model without births and deaths); theorem does not apply.")
    v = v / (v @ w)
    a = 0.0
    for kk in range(len(xs)):
        H = np.array(sp.hessian(f[kk], xs).subs(pt).evalf(), dtype=float)
        a += v[kk] * (w @ H @ w)
    b = 0.0
    for kk in range(len(xs)):
        dfp = np.array([float(sp.diff(f[kk], xi, pk).subs(pt)) for xi in xs])
        b += v[kk] * (w @ dfp)
    assumptions_ok = bool(np.all(others.real < 0))
    if abs(a) < 1e-12 * max(1, abs(b)): cls = "degenerate (a = 0): not decided"
    elif a > 0: cls = "BACKWARD bifurcation (a > 0): an endemic equilibrium exists for R0 < 1"
    else: cls = "FORWARD bifurcation (a < 0): no endemic equilibrium for R0 < 1 near R0 = 1"
    return dict(ok=True, param=k, crit=pstar_n, crit_sym=pstar, a=float(a), b=float(b), v=v, w=w,
                others=others, assumptions_ok=assumptions_ok, classification=cls, backward=bool(a > 0 and abs(b) > 0))


def equilibria(m, overrides=None, n_starts=ST.BIFURCATION["multistart"], seed=ST.BIFURCATION["seed"], scale=None):
    """All positive equilibria found by multi-start root finding, each with a stability flag."""
    xs = [m.x[c] for c in m.compartments]; ps = list(m.p.keys())
    if not hasattr(m, "_eqfun"):
        m._eqfun = (sp.lambdify(xs + [m.p[k] for k in ps], [m.rhs[c] for c in m.compartments], "numpy"),
                    sp.lambdify(xs + [m.p[k] for k in ps], sp.Matrix([m.rhs[c] for c in m.compartments]).jacobian(xs), "numpy"))
    fl, Jl = m._eqfun
    pv = dict(m.parameters); pv.update(overrides or {})
    pvec = [pv[k] for k in ps]
    F = lambda y: np.array(fl(*y, *pvec), dtype=float)
    Jf = lambda y: np.array(Jl(*y, *pvec), dtype=float)
    rng = np.random.default_rng(seed)
    scale = scale or sum(m.init.values())
    found = []
    for _ in range(n_starts):
        y0 = rng.dirichlet(np.ones(len(xs)) * 0.7) * scale * rng.uniform(0.1, 1.6)
        y, info, ier, _msg = fsolve(F, y0, fprime=Jf, full_output=True, xtol=1e-13)
        if ier != 1 or np.max(np.abs(F(y))) > 1e-8 * max(1, scale) or np.any(y < -1e-9 * scale): continue
        if not any(np.allclose(y, z[0], rtol=1e-5, atol=1e-8 * scale) for z in found):
            found.append((y, bool(np.all(np.linalg.eigvals(Jf(y)).real < 0))))
    return found


def diagram(m, R0, name, lo, hi, n=40, scale=None):
    """Numerical bifurcation diagram: total infected at every equilibrium vs R0, with stability."""
    f0 = A.lam(list(m.p.values()), R0.subs({m.x[c]: m.init[c] for c in m.compartments}))
    infi = [m.compartments.index(c) for c in m.infected]
    pts = []
    for v in np.linspace(lo, hi, n):
        pv = dict(m.parameters); pv[name] = v
        r0 = float(f0(*[pv[k] for k in m.p]))
        for y, st in equilibria(m, {name: v}, scale=scale, n_starts=60):
            pts.append((v, r0, float(y[infi].sum() / y.sum()), st))      # infected fraction of the population
    return pts
