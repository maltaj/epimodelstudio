"""Global-stability tools.
 1. verify_lyapunov : symbolic derivative of a user/paper-supplied Lyapunov function + sampled sign check on a domain.
 2. global_dfe_check: Castillo-Chavez, Feng & Huang (2002) criterion for global asymptotic stability of the DFE when R0 <= 1:
      write dx_I/dt = (F-V) x_I - G(x);  if F-V is Metzler with s(F-V)<0 (i.e. R0<1) and G(x) >= 0 on the invariant region,
      then the DFE is globally asymptotically stable.
Everything numerical on a domain is EVIDENCE; only the algebra is symbolic."""
import numpy as np
import sympy as sp
from . import analysis as A


def verify_lyapunov(model, V, reduce=None, domain=None, n=6000, seed=0):
    """V: sympy expression in the model's compartment symbols (after optional `reduce` substitution dict, e.g. {R: 1-S-I}).
    domain(rng) -> dict {symbol: value} sampling the region of interest. Returns symbolic V', its factorisation and the
    largest sampled value of V' (<=0 supports V' <= 0 on that region)."""
    reduce = reduce or {}
    xs = [model.x[c] for c in model.compartments if model.x[c] not in reduce]
    rhs = {model.x[c]: model.rhs[c].subs(reduce) for c in model.compartments if model.x[c] not in reduce}
    Vdot = sp.simplify(sum(sp.diff(V, x) * rhs[x] for x in xs))
    out = dict(vdot=Vdot, vdot_factored=sp.factor(Vdot))
    if domain is not None:
        ps = list(model.p.values())
        f = sp.lambdify(xs + ps, Vdot, "numpy")
        pv = [model.parameters[k] for k in model.p]
        rng = np.random.default_rng(seed); worst = -np.inf
        for _ in range(n):
            pt = domain(rng)
            worst = max(worst, float(f(*[pt[x] for x in xs], *pv)))
        out["max_sampled"] = worst
    return out


def global_dfe_check(model, d, ngm, n=8000, seed=0):
    xs = [model.x[c] for c in model.compartments]
    inf = [model.x[c] for c in model.infected]
    FmV = ngm["F"] - ngm["V"]
    f_inf = sp.Matrix([model.rhs[c] for c in model.infected])
    G = (FmV * sp.Matrix(inf) - f_inf).applyfunc(sp.simplify)
    off = [FmV[i, j] for i in range(FmV.shape[0]) for j in range(FmV.shape[1]) if i != j]
    metzler = all(sp.simplify(e).is_nonnegative is True for e in off)
    # numerical sampling of G on the invariant region
    ps = list(model.p.values()) + list(model.tot)
    g = sp.lambdify(xs + ps, G, "numpy")
    pv = [model.parameters[k] for k in model.p] + [float(sum(model.init.values()))]
    dnum = np.array([float(sp.N(sp.sympify(d[model.x[c]]).subs(model.pvals))) for c in model.compartments])
    tot = float(dnum.sum()) if dnum.sum() > 0 else float(sum(model.init.values()))
    closed = sp.simplify(sum(model.rhs.values())) == 0
    rng = np.random.default_rng(seed); worst = np.inf
    for _ in range(n):
        y = rng.dirichlet(np.ones(len(xs)) * 0.8) * tot * (1.0 if closed else rng.uniform(0.0, 1.0))
        val = np.array(g(*y, *pv), dtype=float).ravel()
        worst = min(worst, float(val.min()))
    def _nonneg(e):          # N = sum(x) > 0 on the region, so only the numerator's sign matters
        num, den = sp.fraction(sp.together(e))
        return (sp.expand(num).is_nonnegative is True) and (den.is_nonnegative is True or den.is_positive is True)
    symbolic = all(_nonneg(e) for e in G)
    return dict(G=G, metzler=metzler, min_G=worst, symbolic=symbolic, holds=bool(symbolic or worst >= -1e-10), closed=closed)
