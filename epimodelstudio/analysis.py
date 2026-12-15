"""Symbolic + numeric analysis. Every result carries a status: DERIVED / CHECKED NUMERICALLY / NOT DECIDED."""
import numpy as np
from . import settings as ST
import sympy as sp
from scipy.integrate import solve_ivp
from scipy.optimize import fsolve

DERIVED, NUM, NODEC = "DERIVED", "CHECKED NUMERICALLY", "NOT DECIDED"


def lam_rhs(model):
    xs = [model.x[c] for c in model.compartments]
    ps = list(model.p.values())
    f = sp.lambdify(xs + ps, [model.rhs[c] for c in model.compartments], "numpy")
    pv = [model.parameters[k] for k in model.p]
    return xs, (lambda t, y: np.array(f(*y, *pv), dtype=float))


def simulate(model, t_end=None, n=600, y0=None):
    _, fun = lam_rhs(model)
    y0 = y0 if y0 is not None else [model.init[c] for c in model.compartments]
    t_end = t_end or model.t_end
    s = solve_ivp(fun, (0, t_end), y0, method=ST.SIM["method"], t_eval=np.linspace(0, t_end, n), rtol=ST.SIM["rtol"], atol=ST.SIM["atol"])
    return s.t, s.y


# ---------------------------------------------------------------- well-posedness
def _unit_interval_substitution(m):
    """Parameters the model file declares to lie between 0 and 1 (fractions, probabilities) with a baseline inside that range. Each p is
    replaced by s/(1+s) with s > 0, which maps (0, 1) onto the positive reals, so that sympy can decide the sign of expressions such as 1 - p."""
    sub, used = {}, []
    for k, info in (getattr(m, "param_info", None) or {}).items():
        lo, hi = info.get("min"), info.get("max")
        if k in m.p and lo == 0 and hi == 1 and 0 < m.parameters[k] < 1:
            s_ = sp.Symbol("s_" + k, positive=True)
            sub[m.p[k]] = s_ / (1 + s_)
            used.append(k)
    return sub, used


def _decides_nonnegative(e):
    """True when sympy can show e >= 0. Different normal forms decide different expressions (factor expands the numerator of a sum of
    fractions so that every term is visibly positive), so several are tried."""
    for f in (lambda z: z, sp.simplify, sp.factor, lambda z: sp.expand(sp.together(z))):
        try:
            if f(e).is_nonnegative:
                return True
        except Exception:
            continue
    return False


def well_posedness(m):
    lines, ok_all = [], True
    sub, used_bound = _unit_interval_substitution(m)[0], []
    for c in m.compartments:
        e = sp.simplify(m.rhs[c].subs(m.x[c], 0))
        ok = e.is_nonnegative
        note = ""
        if not ok and sub and any(q in e.free_symbols for q in sub):
            if _decides_nonnegative(e.subs(sub)):
                ok = True
                used_bound += [str(q) for q in sub if q in e.free_symbols]
                note = " (uses the declared range of the fraction)"
        if not ok:
            # A ratio such as S*I/(S+I+R) is nonnegative wherever its denominator is positive; sympy cannot see that for symbols that are only
            # known to be >= 0. Positive stand-ins for the other compartments decide the sign on the open face; by continuity the closed face follows.
            pos = {q: sp.Symbol(str(q), positive=True) for q in e.free_symbols if q.is_nonnegative and not q.is_positive}
            e2 = sp.simplify(e.subs(pos))
            if _decides_nonnegative(e2):
                ok, note = True, " (positive wherever the compartments are positive; by continuity ≥ 0 on the whole face)"
            elif sub and any(q in e2.free_symbols for q in sub):
                if _decides_nonnegative(e2.subs(sub)):
                    ok, note = True, " (uses the declared range of the fraction and positive compartments, then continuity)"
                    used_bound += [str(q) for q in sub if q in e2.free_symbols]
        ok_all &= bool(ok)
        lines.append(rf"- $\left.\frac{{d{c}}}{{dt}}\right|_{{{c}=0}} = {sp.latex(e)}$ → "
                     + ("**≥ 0**" + note if ok else "sign not decided symbolically"))
    dN = sp.simplify(sum(m.rhs.values()))
    txt = ("**Positivity.** On each face $x_i=0$ of the non-negative orthant the vector field must point inward "
           "(be $\\ge 0$). Then solutions starting in $\\mathbb{R}^n_{\\ge 0}$ stay there.\n\n" + "\n".join(lines))
    if used_bound:
        names = ", ".join(sorted(set(used_bound)))
        txt += (f"\n\n*Assumption used:* the model file declares {names} to lie between 0 and 1 (a fraction), and the positivity statement above holds "
                "for every value in that range. The declaration is an input, not something the tool proves.")
    txt += f"\n\n**Total population.** $N=\\sum x_i$ satisfies $\\frac{{dN}}{{dt}} = {sp.latex(dN)}$."
    if dN == 0:
        txt += "\n\nThe population is **closed**: $N(t)\\equiv N(0)$, so solutions are bounded and live on the simplex."
    else:
        txt += ("\n\nIf every term of $dN/dt$ that is not a recruitment/inflow is a loss proportional to a compartment, "
                "then $dN/dt\\le \\text{inflow}-\\mu_{\\min}N$ and $N(t)\\le\\max(N(0),\\text{inflow}/\\mu_{\\min})$ "
                "(comparison theorem), so solutions are bounded and the model is well posed.")
    return dict(text=txt, status=DERIVED if ok_all else NODEC, dN=dN, closed=(dN == 0))


# ---------------------------------------------------------------- DFE
def dfe(m):
    zero = {m.x[c]: 0 for c in m.infected}
    others = [m.x[c] for c in m.compartments if c not in m.infected]
    eqs = [sp.simplify(m.rhs[c].subs(zero)) for c in m.compartments if c not in m.infected]
    eqs = [e for e in eqs if e != 0]
    from .validate import ModelError
    m.dfe_notes = []
    try:
        sol = sp.solve(eqs, others, dict=True) if eqs else [{}]
    except NotImplementedError:
        sol = None
    if sol is None:
        # Max/Min (for example a clamp such as max(0, 1 - M/K)) defeats the symbolic solver. Pick the branch that is active at the starting values,
        # solve with that branch, and accept the result only if the branch is still the active one at the solution.
        val = {**m.pvals, **{m.x[c]: m.init[c] for c in m.compartments}}
        def branch(e):
            def pick(f):
                return max(f.args, key=lambda a: float(sp.N(a.subs(val)))) if f.func is sp.Max else min(f.args, key=lambda a: float(sp.N(a.subs(val))))
            for f in sorted(e.atoms(sp.Max, sp.Min), key=lambda t: len(str(t))):
                e = e.subs(f, pick(f))
            return e
        has_mm = any(e.atoms(sp.Max, sp.Min) for e in eqs)
        sol = None
        if has_mm:
            try:
                cand = sp.solve([branch(e) for e in eqs], others, dict=True)
            except NotImplementedError:
                cand = []
            ok = []
            for s_ in cand:
                try:
                    if all(abs(float(sp.N(e.subs(s_).subs(val)))) < 1e-6 * (1 + abs(float(sp.N(sp.sympify(next(iter(s_.values()), 1)).subs(val))))) for e in eqs):
                        ok.append(s_)
                except (TypeError, ValueError):
                    pass
            if ok:
                sol = ok
                m.dfe_notes.append("A max/min in the rates was resolved by taking the branch that is active at the starting values; the "
                                   "equilibrium found satisfies the original equations at your parameter values.")
        if sol is None:
            raise ModelError("The disease-free equilibrium could not be found symbolically. The rates probably contain max/min or another form the "
                             "solver cannot handle. Simplify the rate expressions, or remove the clamp, and try again.")
    if not sol:
        raise ModelError("No disease-free equilibrium exists: with the infection removed, the other compartments have no steady state "
                         "(for example recruitment without any loss makes the population grow forever). Check the birth/death flows.")
    # discard biologically infeasible solutions (negative components at the current parameters)
    def feasible(s_):
        try:
            vals = [float(sp.N(sp.sympify(v).subs(m.pvals).subs({m.x[c]: m.init[c] for c in m.compartments}))) for v in s_.values()]
            return all(v >= -1e-12 for v in vals)
        except Exception:
            return True
    feas = [s_ for s_ in sol if feasible(s_)]
    if not feas:
        raise ModelError("The disease-free equilibrium has negative components at your parameter values, so it is not biologically feasible: "
                         "check the rates (for example a loss larger than the recruitment that sustains the population).")
    if len(feas) > 1:
        m.dfe_notes.append(f"{len(feas)} disease-free equilibria exist; the analysis uses the one with the most non-zero components "
                           "(the nontrivial one). The others are not analysed.")
    # several disease-free solutions (e.g. S=0 and S=K(1-d/r) with logistic growth): prefer the one with most non-zero components
    sol = max(feas, key=lambda s: sum(1 for v in s.values() if sp.simplify(v) != 0))
    d = {}
    for c in m.compartments:
        x = m.x[c]
        d[x] = 0 if c in m.infected else sp.simplify(sol.get(x, x))
    free = [x for x, v in d.items() if v == x]
    # conservation laws (closed population, or e.g. separate host and vector totals) may pin down the remaining free variables
    if free and m.laws:
        cons = [sum(w * m.x[c] for c, w in wd.items()).subs(zero) - sym for sym, wd in m.laws]
        sol2 = sp.solve(eqs + cons, others, dict=True)
        if sol2:
            d2 = {m.x[c]: (0 if c in m.infected else sp.simplify(sol2[0].get(m.x[c], m.x[c]))) for c in m.compartments}
            if not [x for x, v in d2.items() if v == x]:
                return d2, []
    return d, free


def to_num(m, expr, d_free_init=True):
    sub = dict(m.pvals)
    if d_free_init:
        sub.update({m.x[c]: m.init[c] for c in m.compartments})
    return float(sp.N(sp.sympify(expr).subs(sub)))



STARTUP_LIMIT_S = 120      # how long a child process may take to start (importing SymPy/SciPy is slow on Windows); not counted in the time limit


def _start_context():
    """'fork' where it exists (Linux, macOS); otherwise 'spawn' (Windows). EPIMODELSTUDIO_START_METHOD forces one, for testing."""
    import multiprocessing as mp
    import os
    want = os.environ.get("EPIMODELSTUDIO_START_METHOD")
    if want:
        return mp.get_context(want)
    return mp.get_context("fork" if "fork" in mp.get_all_start_methods() else "spawn")


def _child(q, payload):
    """Runs in the child process. Reports 'ready' once started so the parent's clock begins at the real start of the work."""
    try:
        fn = payload
        if isinstance(payload, bytes):          # spawn: the function travels as bytes (cloudpickle handles lambdas and closures)
            import cloudpickle
            fn = cloudpickle.loads(payload)
        q.put(("ready", None))
        q.put(("ok", fn()))
    except Exception as e:      # pragma: no cover
        q.put(("err", str(e)))


def call_with_timeout(fn, seconds):
    """Run fn() in a separate process; None on timeout or error. Keeps hopeless symbolic work from hanging the engine (or a web worker).
    Works with both start methods: fork (Linux/macOS) and spawn (Windows)."""
    import queue
    ctx = _start_context(); q = ctx.Queue()
    spawn = ctx.get_start_method() != "fork"
    if spawn:
        try:
            import cloudpickle
            payload = cloudpickle.dumps(fn)
        except Exception:
            return None
    else:
        payload = fn
    pr = ctx.Process(target=_child, args=(q, payload), daemon=True)
    pr.start()
    try:
        try:
            kind, _ = q.get(timeout=STARTUP_LIMIT_S)       # wait for 'ready'
        except queue.Empty:
            return None
        if kind != "ready":
            return None
        try:
            kind, val = q.get(timeout=seconds)             # read the result before waiting for exit (large results would block a join)
        except queue.Empty:
            return None
        return val if kind == "ok" else None
    finally:
        if pr.is_alive():
            pr.terminate()
        pr.join(5)


LIMITS_HIT = []     # steps that returned no result within their time limit during the current analysis (reset by report.analyse)


def bounded(step, fn, seconds):
    """call_with_timeout that also records, in LIMITS_HIT, a step that gave no result within its limit (or failed)."""
    res = call_with_timeout(fn, seconds)
    if res is None:
        LIMITS_HIT.append(dict(step=step, limit_s=float(seconds)))
    return res


def make_rho(K):
    """R0 as an exact-by-numerics spectral radius when no closed form exists. Behaves like a sympy function:
    sp.N(expr.subs(numbers)) evaluates it; A.lam(...) lambdifies it."""
    args = sorted(K.free_symbols, key=str)
    Kf = lam(args, K)
    def _np(*v): return float(max(abs(np.linalg.eigvals(np.array(Kf(*v), dtype=float)))))
    class rho_K(sp.Function):
        _np_func = staticmethod(_np)
        @classmethod
        def eval(cls, *a): return None
        def _eval_evalf(self, prec):
            try: return sp.Float(_np(*[float(x) for x in self.args]), prec)
            except (TypeError, ValueError): return None
    return rho_K(*args) if args else sp.Float(_np())


def has_rho(expr):
    return any(getattr(f.func, "_np_func", None) is not None for f in sp.sympify(expr).atoms(sp.Function))


def lam(args, expr):
    """sympy.lambdify that also understands the rho_K fallback and an unevaluated product F * V^-1 (used when simplifying a large NGM timed out:
    lambdify of the unevaluated inverse takes minutes, so the factors are lambdified one by one and combined numerically)."""
    if isinstance(expr, sp.MatMul) and any(isinstance(a, sp.Inverse) for a in expr.args):
        parts = [(isinstance(a, sp.Inverse), lam(args, a.arg if isinstance(a, sp.Inverse) else a)) for a in expr.args]
        def _prod(*v):
            out = None
            for inv, f in parts:
                M = np.array(f(*v), dtype=float)
                if inv: M = np.linalg.inv(M)
                out = M if out is None else out @ M
            return out
        return _prod
    mods = {}
    probe = sp.Matrix(list(expr)) if isinstance(expr, (list, tuple)) else sp.sympify(expr)
    for f in probe.atoms(sp.Function):
        fn = getattr(f.func, "_np_func", None)
        if fn is not None: mods[f.func.__name__] = fn
    return sp.lambdify(args, expr, modules=[mods, "numpy"])


# ---------------------------------------------------------------- NGM
def _zero_ngm(m, Fm, Vm, K, Fvec, Vvec):
    if not any(f.infection for f in m.flows):
        raise ValueError("R0 = 0: no flow is flagged as a new infection into an infected compartment.")
    # new infections exist but vanish to first order at the DFE (e.g. incidence ~ I^2): a small outbreak cannot invade
    return dict(F=Fm, V=Vm, K=K, R0=sp.Integer(0), eigs=[], Fvec=Fvec, Vvec=Vvec, closed_form=True, zero=True)


def ngm(m, d):
    inf = [m.x[c] for c in m.infected]
    Fvec = []
    for c in m.infected:
        F = sp.Integer(0)
        for f, e in zip(m.flows, m.fluxes):
            if f.infection and f.dst == c:
                F += e
        Fvec.append(F)
    Vvec = [sp.expand(F - m.rhs[c]) for F, c in zip(Fvec, m.infected)]
    Fraw = sp.Matrix(Fvec).jacobian(inf).subs(d)
    Vraw = sp.Matrix(Vvec).jacobian(inf).subs(d)

    def _simplified():
        Fs = Fraw.applyfunc(sp.simplify); Vs = Vraw.applyfunc(sp.simplify)
        return Fs, Vs, (Fs * Vs.inv()).applyfunc(sp.simplify)
    got = call_with_timeout(_simplified, ST.TIMEOUTS["ngm_symbolic_s"])
    if got is None:
        # Symbolic simplification of F, V and F V^-1 is unbounded in cost for large models (a vector-host model with 8 infected compartments
        # did not finish in 9 minutes). Fall back to the unsimplified matrices; R0 is then the spectral radius computed numerically.
        Fm, Vm = Fraw, Vraw
        K = sp.MatMul(Fm, sp.Inverse(Vm))
        if all(Fm[i, j] == 0 for i in range(Fm.shape[0]) for j in range(Fm.shape[1])):
            return _zero_ngm(m, Fm, Vm, Fm, Fvec, Vvec)
        return dict(F=Fm, V=Vm, K=K, R0=make_rho(K), eigs=[], Fvec=Fvec, Vvec=Vvec, closed_form=False, simplify_timeout=True)
    Fm, Vm, K = got
    nonzero_rows = [i for i in range(Fm.shape[0]) if any(Fm[i, j] != 0 for j in range(Fm.shape[1]))]
    if len(nonzero_rows) == 1:          # rank-one NGM (new infections enter a single compartment): R0 = trace(K)
        ev = {sp.simplify(K.trace()): 1}
    else:
        got = bounded("R0 eigenvalues", lambda: {sp.simplify(k): v for k, v in K.eigenvals().items()}, ST.TIMEOUTS["r0_eigenvalues_s"])
        if got is None:
            if all(Fm[i, j] == 0 for i in range(Fm.shape[0]) for j in range(Fm.shape[1])):
                return _zero_ngm(m, Fm, Vm, K, Fvec, Vvec)
            return dict(F=Fm, V=Vm, K=K, R0=make_rho(K), eigs=[], Fvec=Fvec, Vvec=Vvec, closed_form=False)
        ev = got
    nz = [k for k in ev if k != 0]
    if not nz:
        return _zero_ngm(m, Fm, Vm, K, Fvec, Vvec)
    if len(nz) == 1:
        R0 = sp.factor(nz[0])
    else:   # several non-zero eigenvalues: R0 is the largest, determined numerically
        vals = [to_num(m, k) for k in nz]
        R0 = nz[int(np.argmax(vals))]
    return dict(F=Fm, V=Vm, K=K, R0=R0, eigs=nz, Fvec=Fvec, Vvec=Vvec, closed_form=True, multi=len(nz) > 1)


def r0_exact(ng):
    """True when R0 is an exact symbolic result: a closed form exists and it is the single non-zero eigenvalue of K.
    With several non-zero eigenvalues R0 is the largest one at the entered values, so it is a numerical choice."""
    return bool(ng.get("closed_form", True)) and not ng.get("multi", False)


# ---------------------------------------------------------------- Routh-Hurwitz
def hurwitz_conditions(M):
    lam = sp.Symbol("lambda")
    P = sp.Poly((lam * sp.eye(M.shape[0]) - M).det(), lam)
    n = P.degree()
    a = [sp.simplify(c) for c in P.all_coeffs()]      # a[0]=1 ... a[n]
    def coef(k): return a[k] if 0 <= k <= n else 0
    dets = []
    for k in range(1, n + 1):
        H = sp.Matrix(k, k, lambda i, j: coef(2 * (j + 1) - (i + 1)))
        dets.append(sp.factor(sp.simplify(H.det())))
    return P, a, dets


def hurwitz_numeric(M):
    """Numeric Routh-Hurwitz for matrices where the symbolic determinants are too large (dimension > 4)."""
    Mn = np.array(M, dtype=float)
    c = np.poly(Mn)                   # 1, a1, ..., an
    n = len(c) - 1
    coef = lambda k: c[k] if 0 <= k <= n else 0.0
    dets = [float(np.linalg.det(np.array([[coef(2 * (j + 1) - (i + 1)) for j in range(k)] for i in range(k)]))) for k in range(1, n + 1)]
    return c, dets


# ---------------------------------------------------------------- equilibria
def solve_with_timeout(eqs, xs, seconds=25):
    """sympy.solve in a child process so a hopeless symbolic solve cannot hang the engine (or a web worker)."""
    return call_with_timeout(lambda: sp.solve(eqs, xs, dict=True), seconds)


def _solve_elim(eqs, xs, inf):
    """Solve by eliminating compartments that appear linearly (S, R, ...) and dividing out the trivial factor I = 0."""
    eqs = [sp.together(e) for e in eqs]; vars_ = list(xs); order = []; sub = {}
    progress = True
    while progress:
        progress = False
        best = None
        for v in [x for x in vars_ if x not in inf]:
            for i, e in enumerate(eqs):          # candidate: equation linear in v; keep the one with the simplest solution
                num, den = sp.fraction(sp.together(e))
                if e.has(v) and not den.has(v) and sp.degree(num, v) == 1:
                    val = sp.solve(num, v)[0]; cost = sp.count_ops(val)
                    if best is None or cost < best[0]: best = (cost, v, i, val)
        if best:
            _, v, i, val = best
            sub[v] = val; order.append(v)
            eqs = [sp.together(q.subs(v, val)) for j, q in enumerate(eqs) if j != i]
            vars_.remove(v); progress = True
    rest = []
    for e in eqs:
        num = sp.numer(sp.together(sp.simplify(e)))
        if num == 0: continue
        const, facs = sp.factor_list(num)
        state = set(xs)
        keep = sp.Mul(*[f ** k for f, k in facs if f not in inf and (f.free_symbols & state)])
        if keep == 1:
            # Only infected variables (and a non-zero constant) are left, so the equation cannot hold when every infected
            # compartment is positive: there is no endemic solution on this branch. Dropping it would leave a free variable
            # and return a point that is not an equilibrium (closed SEIR: S = 0, E = gamma I / sigma, I free).
            return []
        rest.append(sp.expand(keep))
    sols = sp.solve(rest, vars_, dict=True) if rest else [{}]
    out = []
    for sol in sols:
        full = dict(sol)
        for v in reversed(order): full[v] = sp.simplify(sub[v].subs(full))
        out.append(full)
    return out


def endemic(m, closed, seconds=None):
    if seconds is None:
        seconds = ST.TIMEOUTS["endemic_solve_s"]       # read at call time, so a changed setting takes effect
    xs = [m.x[c] for c in m.compartments]
    eqs = [m.rhs[c] for c in m.compartments]
    NT = sp.Symbol("N_T", positive=True)
    if closed and m.laws:
        # each conservation law replaces one (redundant) balance equation
        dropped = []
        for sym, wd in m.laws:
            j = [i for i, c in enumerate(m.compartments) if c in wd and i not in dropped][-1]
            dropped.append(j)
        eqs = [e for i, e in enumerate(eqs) if i not in dropped] + [sum(w * m.x[c] for c, w in wd.items()) - sym for sym, wd in m.laws]
    elif closed:
        eqs = eqs[:-1] + [sum(xs) - NT]
    inf_syms = {m.x[c] for c in m.infected}
    raw = bounded("endemic elimination", lambda: _solve_elim(eqs, xs, inf_syms), seconds * ST.TIMEOUTS["endemic_elimination_fraction"]) \
        or bounded("endemic solve", lambda: sp.solve(eqs, xs, dict=True), seconds * (1 - ST.TIMEOUTS["endemic_elimination_fraction"]))
    if raw is None:
        return [], NODEC, NT
    sols = []
    for s in raw:
        if all(s.get(m.x[c], m.x[c]) == 0 for c in m.infected):
            continue
        sols.append({k: sp.simplify(v) for k, v in s.items()})
    return sols, (DERIVED if sols else NODEC), NT


def numeric_endemic(m, t_long=None):
    """Long-run state: integrate until the state has stopped changing, then polish with a root finder.
    A fixed horizon is wrong when the slowest process (births and deaths, waning immunity) is much slower than the epidemic: the infection then
    fades to a tiny level, looks extinct, and only returns over decades. So the horizon is doubled until a whole segment changes the state by
    almost nothing (or an evaluation budget is used up)."""
    xs, fun = lam_rhs(m)
    eq = ST.EQUILIBRIUM
    floor = eq["state_floor"]     # rounding noise can make a tiny infected state negative, and a negative state then grows without bound; the floor stops that
    f = lambda t, v: fun(t, np.maximum(v, floor))
    y = np.array([m.init[c] for c in m.compartments], dtype=float)
    seg = t_long or m.t_end * eq["long_run_factor"]
    used = 0
    for _ in range(eq["max_doublings"] + 1):
        s = solve_ivp(f, (0, seg), y, method=eq["method"], rtol=eq["rtol"], atol=eq["atol"])
        y_new = s.y[:, -1]
        used += s.nfev
        moved = float(np.max(np.abs(y_new - y)))
        y = y_new
        if moved <= eq["settle_tol"] * max(1.0, float(np.max(np.abs(y)))):
            break
        if 2 * used > eq["max_evaluations"]:          # the next segment would be twice as long as this one
            break
        seg *= 2
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)       # 'not making good progress' is reported through the residual below instead
        polished = fsolve(lambda v: fun(0, v), y, xtol=eq["xtol"])
    # The integrated state is already settled. When equilibria form a continuum (closed populations: no births, deaths or waning), the
    # system is singular along the continuum and the root finder can wander far along it, away from the state the epidemic really reaches
    # (and break conservation of the total). Polishing is accepted only when it stays next to the integrated state.
    if float(np.max(np.abs(polished - y))) <= eq["polish_max_move"] * max(1.0, float(np.max(np.abs(y)))):
        y = polished
    res = np.max(np.abs(fun(0, y)))
    return y, res


def jac_num(m, point):
    xs = [m.x[c] for c in m.compartments]
    J = sp.Matrix([m.rhs[c] for c in m.compartments]).jacobian(xs)
    f = sp.lambdify(xs + list(m.p.values()), J, "numpy")
    return np.array(f(*point, *[m.parameters[k] for k in m.p]), dtype=float)


# ---------------------------------------------------------------- sensitivity
def sensitivity(m, R0):
    """Normalised forward sensitivity index of R0 for each parameter it depends on. The symbolic derivative runs under a time limit
    (settings.TIMEOUTS["sensitivity_s"]); without a closed form of R0, or when the limit is reached, the index is a central finite
    difference of the numerical R0 and carries the symbol \\text{(numeric)}."""
    out = {}
    base = to_num(m, R0)
    todo = [(k, p) for k, p in m.p.items() if p in R0.free_symbols]
    sym = None
    if not has_rho(R0):
        sym = bounded("sensitivity", lambda: {k: sp.simplify(sp.diff(R0, p) * p / R0) for k, p in todo}, ST.TIMEOUTS["sensitivity_s"])
    for k, p in todo:
        if sym is not None:
            out[k] = (sym[k], to_num(m, sym[k]))
        else:                                     # no closed form, or no result in time: central finite difference of the numeric R0
            h = 1e-5 * max(abs(m.parameters[k]), 1e-3); old = m.parameters[k]
            m.parameters[k] = old + h; up = to_num(m, R0)
            m.parameters[k] = old - h; dn = to_num(m, R0); m.parameters[k] = old
            out[k] = (sp.Symbol("\\text{(numeric)}"), (up - dn) / (2 * h) * old / base)
    return base, out


# ---------------------------------------------------------------- Lyapunov (numerical evidence only)
def lyapunov_evidence(m, ee, n=ST.LYAPUNOV_EVIDENCE["samples"], trials=ST.LYAPUNOV_EVIDENCE["trials"], seed=ST.LYAPUNOV_EVIDENCE["seed"]):
    """Volterra-type candidate V = sum c_i (x_i - x_i* ln x_i) over compartments that feed back into other equations
    (pure sinks such as R are excluded). The weights c_i >= 0 are optimised by linear programming over the sampled points.
    This is EVIDENCE, not a proof. Returns (worst dV/dt over samples for best weights, weights, included compartments)."""
    xs, fun = lam_rhs(m)
    feeds = [any(m.x[c] in m.rhs[o].free_symbols for o in m.compartments if o != c) for c in m.compartments]
    idx = [i for i, f in enumerate(feeds) if f and ee[i] > 1e-12]
    rng = np.random.default_rng(seed)
    tot = float(sum(ee))
    pts = []
    for _ in range(n):
        y = rng.dirichlet(np.ones(len(ee))) * tot * rng.uniform(0.3, 1.0)
        pts.append(np.maximum(y, 1e-9))
    F = np.array([fun(0, y) for y in pts]); Y = np.array(pts)
    G = np.array([(1 - ee[i] / Y[:, i]) * F[:, i] for i in idx])      # per-compartment contribution to dV/dt
    from scipy.optimize import linprog
    k = len(idx)
    # minimise t subject to  w . G[:, s] <= t for every sample s,  sum(w) = 1,  w >= 0   (linear program)
    c = np.zeros(k + 1); c[-1] = 1
    A_ub = np.hstack([G.T, -np.ones((G.shape[1], 1))]); b_ub = np.zeros(G.shape[1])
    A_eq = np.zeros((1, k + 1)); A_eq[0, :k] = 1
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=[1], bounds=[(0, None)] * k + [(None, None)])
    return float(res.x[-1]), res.x[:k], [m.compartments[i] for i in idx]


# ---------------------------------------------------------------- stability of endemic equilibria, Hopf detection
def _ee_evaluator(m, ee_sym):
    """Compile once: params dict -> list of (point, eigenvalues) for every positive endemic equilibrium, largest infection first."""
    xs = [m.x[c] for c in m.compartments]
    args = xs + list(m.p.values()) + list(m.tot)
    fe = []
    for s_ in ee_sym:
        try: fe.append(lam(args, [sp.sympify(s_.get(m.x[c], m.x[c])) for c in m.compartments]))
        except Exception: pass
    J = sp.Matrix([m.rhs[c] for c in m.compartments]).jacobian(xs)
    fJ = sp.lambdify(xs + list(m.p.values()), J, "numpy")
    idx = [m.compartments.index(c) for c in m.infected]
    init = [m.init[c] for c in m.compartments]
    tv = [float(m.pvals[t]) for t in m.tot]

    def ev(params):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return _ev(params)

    def _ev(params):
        pv = [params[k] for k in m.p]
        res = []
        for f in fe:
            try: v = np.array(f(*init, *pv, *tv), dtype=complex)
            except Exception: continue
            if np.max(np.abs(v.imag)) > 1e-9 or not np.all(np.isfinite(v.real)) or np.any(v.real < -1e-12): continue
            v = v.real
            if np.all(v[idx] > 1e-12):
                res.append((v, np.linalg.eigvals(np.array(fJ(*v, *pv), dtype=float))))
        return sorted(res, key=lambda t: -float(np.sum(t[0][idx])))
    return ev


def endemic_stability(m, ee_sym):
    """Local stability of every positive endemic equilibrium at the current parameters (eigenvalues of the Jacobian)."""
    out = []
    for v, ev in _ee_evaluator(m, ee_sym)(m.parameters):
        s = float(np.max(ev.real))
        osc = bool(np.any(np.abs(ev.imag) > 1e-9 * max(1.0, float(np.max(np.abs(ev))))))   # a complex pair: spiral approach / departure
        out.append(dict(point=v, eig=ev, stable=s < 0, oscillatory=osc, spectral_abscissa=s))
    return out


def hopf_scan(m, ee_sym, name, lo, hi, n=120):
    """Scan one parameter and report where a branch of endemic equilibria changes stability through a complex pair
    (Hopf candidates: real part of the leading pair crosses zero with non-zero imaginary part), refined by bisection.
    Numerical evidence for a Hopf bifurcation; the first Lyapunov coefficient (direction of the cycle) is not computed."""
    ev = _ee_evaluator(m, ee_sym)
    def lead(val, k):
        par = dict(m.parameters); par[name] = val
        res = ev(par)
        if k >= len(res): return None
        e = res[k][1]; i = int(np.argmax(e.real))
        return float(e[i].real), float(abs(e[i].imag))
    grid = np.linspace(lo, hi, n); found = []
    for k in range(3):
        prev = None
        for g in grid:
            cur = lead(g, k)
            if cur is None: prev = None; continue
            if prev and prev[1][0] * cur[0] < 0 and min(prev[1][1], cur[1]) > 1e-6:
                a_, b_ = prev[0], g
                for _ in range(60):
                    mid = 0.5 * (a_ + b_); lm = lead(mid, k)
                    if lm is None: break
                    if lead(a_, k)[0] * lm[0] <= 0: b_ = mid
                    else: a_ = mid
                v = 0.5 * (a_ + b_); lm = lead(v, k)
                if lm: found.append(dict(branch=k, value=float(v), frequency=lm[1],
                                         direction="stable->unstable" if cur[0] > 0 else "unstable->stable"))
            prev = (g, cur)
    return found
