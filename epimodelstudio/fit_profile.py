"""Profile-likelihood intervals (fitting, step 5).

For one fitted quantity the profile log-likelihood is the highest log-likelihood reachable when that quantity is held at a given value and
every other fitted quantity is re-optimised. The interval at level L is the set of values whose profile is within chi2(L, 1 d.f.)/2 of the
maximum (1.92 for 95 %). It is found by walking out from the estimate in steps that double, then locating the crossing by root finding on
the position between the bounds (the same linear or log position the optimiser uses).

What the result says and does not say:
- It is a pointwise interval for each quantity on its own, not a joint region, and it relies on the chi-square approximation to the
  likelihood-ratio statistic, which can be poor with few observations. The report states both.
- When the profile has not fallen below the threshold by the time the walk reaches a bound, that side is NOT DETERMINED by the data: the
  limit given is the bound, `open` is true, and the text says so. A flat profile is not turned into a confident number.
- If any profile point is higher than the reported maximum, the fit had not found the best point: this is reported with the better values and
  the intervals are not to be trusted until the fit is run again from them.
- Every curve is kept (value and log-likelihood at each point) so it can be plotted, and every constrained fit counts toward a time budget
  that can also be cancelled; a stopped run reports the quantities it finished.
"""
import math
import time

import numpy as np
from scipy.optimize import brentq, minimize
from scipy.stats import chi2

from .fit_opt import BIG, FitError, Free

STEP0 = 0.01                       # first step away from the estimate, as a fraction of the position range between the bounds
EDGE = 1e-3                        # an estimate this close to a bound (in position) counts as sitting on it
POINT_TOL = 5e-3                   # allowed distance of an endpoint's profile value from the threshold (log-likelihood units)


class _Stop(Exception):
    def __init__(self, why):
        self.why = why


def drop_for(level):
    """Fall in log-likelihood that defines the interval: chi-square quantile with one degree of freedom, halved."""
    if not isinstance(level, (int, float)) or isinstance(level, bool) or not 0.5 <= level < 1:
        raise FitError("'level' must be a number from 0.5 up to (not including) 1, for example 0.95.")
    return float(chi2.ppf(level, 1)) / 2.0


class _Profiler:
    """Profile of one quantity k of a fit. `f(theta_dict) -> log-likelihood`; `frees` are the fitted quantities; `u_hat` the optimum on the
    search scale; `check()` raises _Stop when the budget is spent or the run is cancelled."""

    def __init__(self, f, frees, u_hat, ll_hat, k, x_hat, drop, check):
        self.f, self.frees, self.ll_hat, self.k, self.drop, self.check = f, frees, float(ll_hat), k, drop, check
        self._x_hat = float(x_hat)
        self.fk = frees[k]
        self.others = [i for i in range(len(frees)) if i != k]
        self.u_hat_others = np.array([u_hat[i] for i in self.others], dtype=float)
        self.thr = self.ll_hat - drop
        self.cache = {}                  # position z -> (profile log-likelihood, nuisance optimum on the search scale)
        self.n_fits = 0
        self.best_seen = (self.ll_hat, None)

    def _theta(self, x_k, v):
        t = {self.frees[i].key: self.frees[i].from_u(vi) for i, vi in zip(self.others, v)}
        t[self.fk.key] = x_k
        return t

    def _opt(self, x_k, v0):
        def obj(v):
            self.check()
            ll = self.f(self._theta(x_k, v))
            return -ll if math.isfinite(ll) else BIG
        best_f, best_v = obj(v0), np.array(v0, dtype=float)
        for _ in range(4):
            res = minimize(obj, best_v, method="Nelder-Mead",
                           options=dict(xatol=1e-6, fatol=1e-9, maxfev=400 * len(v0), adaptive=len(v0) > 2,
                                        initial_simplex=np.array([best_v] + [best_v + 0.2 * e for e in np.eye(len(v0))])))
            gain = best_f - res.fun
            if res.fun < best_f:
                best_f, best_v = float(res.fun), np.array(res.x)
            if gain < 1e-7:
                break
        return -best_f, best_v

    def at(self, z):
        """Profile log-likelihood with the quantity held at position z (z = 0 or 1 is the bound itself)."""
        key = round(float(z), 12)
        if key in self.cache:
            return self.cache[key][0]
        x_k = self.fk.lo if z <= 0 else self.fk.hi if z >= 1 else self.fk.x(z)
        self.n_fits += 1
        if not self.others:
            self.check()
            ll = self.f({self.fk.key: x_k})
            ll = ll if math.isfinite(ll) else -BIG
            self.cache[key] = (ll, np.array([]))
        else:
            near = min(self.cache, key=lambda c: abs(c - z)) if self.cache else None
            v0 = self.cache[near][1] if near is not None else self.u_hat_others
            ll, v = self._opt(x_k, v0)
            if ll < self.thr and near is not None:                                   # a crossing must not be an artefact of the warm start
                ll2, v2 = self._opt(x_k, self.u_hat_others)
                if ll2 > ll:
                    ll, v = ll2, v2
            self.cache[key] = (ll, v)
        ll = self.cache[key][0]
        if ll > self.best_seen[0] + 1e-6:
            self.best_seen = (ll, (x_k, self.cache[key][1]))
        return ll

    def side(self, z_hat, direction):
        """Walk from the estimate to one side. Returns (limit value, status, text) with status 'found' or 'bound'."""
        edge = 1.0 if direction > 0 else 0.0
        if abs(z_hat - edge) < EDGE:
            x = self.fk.hi if direction > 0 else self.fk.lo
            return x, "bound", "the estimate sits on this bound", None
        z_in, i = z_hat, 1
        while True:
            z_try = z_hat + direction * STEP0 * (2 ** i - 1)
            z_try = min(max(z_try, 0.0), 1.0)
            ll = self.at(z_try)
            if ll < self.thr:
                break
            z_in = z_try
            if z_try in (0.0, 1.0):
                x = self.fk.hi if direction > 0 else self.fk.lo
                return x, "bound", ("the log-likelihood stays within the threshold all the way to the bound, so these data do not "
                                    "determine this side"), None
            i += 1
        a, b = (z_in, z_try) if z_in < z_try else (z_try, z_in)
        z_star = brentq(lambda z: self.at(z) - self.thr, a, b, xtol=1e-6, rtol=1e-9, maxiter=60)
        return self.fk.x(z_star), "found", "", self.at(z_star)

    def run(self):
        z_hat = self.fk.z(self._x_hat)
        lo, lo_s, lo_t, lo_l = self.side(z_hat, -1)
        hi, hi_s, hi_t, hi_l = self.side(z_hat, +1)
        pts = sorted((self.fk.lo if z <= 0 else self.fk.hi if z >= 1 else self.fk.x(z), v[0]) for z, v in self.cache.items())
        pts.append((self._x_hat, self.ll_hat))
        pts.sort()
        return lo, lo_s, lo_t, lo_l, hi, hi_s, hi_t, hi_l, pts


def profile(fit, keys=None, level=0.95, time_budget_s=900.0, progress=None, cancel=None):
    """Profile-likelihood intervals for the fitted quantities of a FitResult (all of them, or those named in `keys`).
    `progress(done, total, key, elapsed_s)` is called after each quantity; `cancel()` returning True stops the run. Returns a ProfileResult."""
    if fit.best is None:
        raise FitError("There is no fitted optimum to profile: the fit found no point where the model could be simulated.")
    frees, ll = fit.frees, fit.likelihood
    names = [f.key for f in frees]
    keys = list(keys) if keys is not None else names
    for k in keys:
        if k not in names:
            import difflib
            close = difflib.get_close_matches(k, names, n=1)
            raise FitError(f"'{k}' was not fitted, so it has no profile." + (f" Did you mean '{close[0]}'?" if close else f" Fitted: {', '.join(names)}."))
    drop = drop_for(level)
    t0 = time.perf_counter()

    def check():
        if cancel is not None and cancel():
            raise _Stop("cancelled")
        if time.perf_counter() - t0 > time_budget_s:
            raise _Stop("time budget")

    u_hat = np.array(fit.best["u_end"], dtype=float)
    out, stopped, better = [], None, None
    for n, k in enumerate(keys, 1):
        i = names.index(k)
        pr = _Profiler(ll, frees, u_hat, fit.loglik, i, fit.theta[k], drop, check)
        try:
            lo, lo_s, lo_t, lo_l, hi, hi_s, hi_t, hi_l, pts = pr.run()
        except _Stop as s:
            stopped = s.why
            break
        rec = dict(key=k, estimate=pr._x_hat, lower=lo, upper=hi, lower_status=lo_s, upper_status=hi_s,
                   lower_open=lo_s == "bound", upper_open=hi_s == "bound", lower_profile=lo_l, upper_profile=hi_l, level=level, drop=drop,
                   n_constrained_fits=pr.n_fits, curve=[[float(a), float(b)] for a, b in pts],
                   notes=[t for t in (("lower: " + lo_t) if lo_t else "", ("upper: " + hi_t) if hi_t else "") if t])
        if lo_s == "bound" and not lo_t.startswith("the estimate"):
            rec["notes"].append("lower side is not determined by these data: the interval is reported as extending to the lower bound")
        if hi_s == "bound" and not hi_t.startswith("the estimate"):
            rec["notes"].append("upper side is not determined by these data: the interval is reported as extending to the upper bound")
        out.append(rec)
        if pr.best_seen[1] is not None:
            cand = dict(key=k, loglik=pr.best_seen[0], at_value=pr.best_seen[1][0])
            if better is None or cand["loglik"] > better["loglik"]:
                better = cand
        if progress is not None:
            progress(n, len(keys), k, time.perf_counter() - t0)
    return ProfileResult(fit, out, level, drop, stopped, better, time.perf_counter() - t0)


def _monotone_pivot(fit, fn):
    """The fitted model parameter or initial value along which R0 moves strictly in one direction over its whole bounds (others at the estimate),
    the one that moves it most; with the R0 values at its two bounds. Returns (Free, r_at_lo, r_at_hi) or None."""
    best = None
    for f in fit.frees:
        if f.kind not in ("parameter", "initial"):
            continue
        xs = [f.x(z) for z in np.linspace(0.0, 1.0, 25)]
        try:
            v = np.array([fn(dict(fit.theta, **{f.key: x})) for x in xs], dtype=float)
        except (ZeroDivisionError, ValueError, FloatingPointError, np.linalg.LinAlgError):
            continue
        if not np.all(np.isfinite(v)):
            continue
        d = np.diff(v)
        scale = max(float(np.max(np.abs(v))), 1e-12)
        if not (np.all(d > 1e-9 * scale) or np.all(d < -1e-9 * scale)):
            continue
        move = abs(v[-1] - v[0]) / scale
        if best is None or move > best[0]:
            best = (move, f, float(v[0]), float(v[-1]))
    return None if best is None else best[1:]


def profile_r0(fit, level=0.95, time_budget_s=300.0, cancel=None, model_r0=None):
    """Profile-likelihood interval for R0 (the reproduction number of the engine's next-generation matrix, or the control number at the initial
    state), as a derived quantity: for each value r, the highest log-likelihood reachable with R0 held at r and the other fitted quantities
    re-optimised. R0 is held by solving for one fitted quantity (the pivot: a parameter or initial value that moves R0 strictly one way over its
    bounds), so every point on the profile has exactly R0 = r. Values of r that the bounds of the pivot cannot reach, given the other quantities,
    are infeasible. A side that reaches the end of the R0 range reachable through the pivot's bounds is reported open.
    Returns a JSON-ready dict; `available` is false, with the reason, when R0 has no numeric form or no pivot exists."""
    from .fit_region import r0_function
    if fit.best is None:
        raise FitError("There is no fitted optimum to profile: the fit found no point where the model could be simulated.")
    fn = model_r0 if model_r0 is not None else r0_function(fit.likelihood.model)
    if fn is None:
        return dict(available=False, reason="R0 has no numeric form for this model (it is 0 to first order, or its computation did not finish).")
    piv = _monotone_pivot(fit, fn)
    if piv is None:
        return dict(available=False, reason="no single fitted quantity moves R0 strictly one way over its whole range, so R0 cannot be held fixed exactly; "
                                            "use the sampled range of R0 instead.")
    pf, r_a, r_b = piv
    r_hat = float(fn(fit.theta))
    r_lo, r_hi = min(r_a, r_b), max(r_a, r_b)
    r_lo, r_hi = min(r_lo, r_hat), max(r_hi, r_hat)
    if not r_lo < r_hi:
        return dict(available=False, reason="R0 does not change over the bounds of any fitted quantity.")
    rfree = Free("R0", "derived", r_lo, r_hi, r_hat, "linear")
    kept = [f for f in fit.frees if f.key != pf.key]
    frees2 = kept + [rfree]
    names = [f.key for f in fit.frees]
    u_hat = np.array(fit.best["u_end"], dtype=float)
    u2 = np.array([u_hat[names.index(f.key)] for f in kept] + [rfree.to_u(r_hat)], dtype=float)
    sign = 1.0 if r_b > r_a else -1.0                                                  # direction of R0 along the pivot

    def f2(theta2):
        r = float(theta2["R0"])
        base = {k: v for k, v in theta2.items() if k != "R0"}
        g = lambda x: float(fn(dict(fit.theta, **base, **{pf.key: x}))) - r
        try:
            ga, gb = g(pf.lo), g(pf.hi)
            if not (math.isfinite(ga) and math.isfinite(gb)) or ga * gb > 0:
                return -BIG                                                           # this R0 cannot be reached with these other values
            x = pf.lo if ga == 0 else pf.hi if gb == 0 else brentq(g, pf.lo, pf.hi, xtol=1e-12, rtol=1e-12, maxiter=200)
        except (ZeroDivisionError, ValueError, FloatingPointError, np.linalg.LinAlgError):
            return -BIG
        ll = fit.likelihood(dict(base, **{pf.key: x}))
        return ll if math.isfinite(ll) else -BIG

    drop = drop_for(level)
    t0 = time.perf_counter()

    def check():
        if cancel is not None and cancel():
            raise _Stop("cancelled")
        if time.perf_counter() - t0 > time_budget_s:
            raise _Stop("time budget")

    pr = _Profiler(f2, frees2, u2, fit.loglik, len(frees2) - 1, r_hat, drop, check)
    try:
        lo, lo_s, lo_t, lo_l, hi, hi_s, hi_t, hi_l, pts = pr.run()
    except _Stop as s:
        return dict(available=True, complete=False, stopped=s.why, key="R0", estimate=r_hat, pivot=pf.key, level=level,
                    reason=f"stopped ({s.why}) before the interval was found")
    notes = [t for t in (("lower: " + lo_t) if lo_t else "", ("upper: " + hi_t) if hi_t else "") if t]
    for side, s_, t_ in (("lower", lo_s, lo_t), ("upper", hi_s, hi_t)):
        if s_ == "bound" and not t_.startswith("the estimate"):
            notes.append(f"{side} side is not determined: R0 can go no further through the bounds of {pf.key} ({pf.lo:g} to {pf.hi:g}); widen them to look further")
    better = None if pr.best_seen[1] is None else dict(loglik=pr.best_seen[0], at_value=pr.best_seen[1][0])
    return dict(available=True, complete=True, key="R0", pivot=pf.key, estimate=r_hat, lower=lo, upper=hi, lower_status=lo_s, upper_status=hi_s,
                lower_open=lo_s == "bound", upper_open=hi_s == "bound", lower_profile=lo_l, upper_profile=hi_l, level=level, drop=drop,
                n_constrained_fits=pr.n_fits, curve=[[float(a), float(b)] for a, b in pts], notes=notes, better_point=better,
                method="profile likelihood of R0 as a derived quantity, held fixed by solving for " + pf.key + " (pointwise; chi-square approximation)",
                elapsed_s=time.perf_counter() - t0)


class ProfileResult:
    def __init__(self, fit, intervals, level, drop, stopped, better, elapsed):
        self.fit, self.intervals, self.level, self.drop, self.elapsed = fit, intervals, level, drop, elapsed
        self.r0 = None                                                                # set with `profile_r0` when it was run
        self.status = "complete" if not stopped else f"stopped: {stopped}"
        self.better = better
        self.checks = self._checks()

    def _checks(self):
        rows = []
        def row(key, name, ok, detail):
            rows.append(dict(key=key, name=name, status="pass" if ok else "FAIL", detail=detail))
        if not self.intervals:
            return rows
        row("no_better_point", "No profile point has a higher log-likelihood than the reported maximum", self.better is None,
            "none found" if self.better is None else f"{self.better['key']} = {self.better['at_value']:.6g} reached {self.better['loglik']:.6f}, "
            f"above {self.fit.loglik:.6f}: run the fit again from there")
        thr = self.fit.loglik - self.drop
        bad = [f"{r['key']} {side}" for r in self.intervals for side in ("lower", "upper")
               if r[f"{side}_status"] == "found" and abs(r[f"{side}_profile"] - thr) > POINT_TOL]
        row("endpoints_on_threshold", "Each found endpoint has a profile value on the threshold", not bad,
            "all within 0.005" if not bad else "off the threshold: " + ", ".join(bad))
        row("contains_estimate", "Every interval contains its estimate",
            all(r["lower"] <= r["estimate"] <= r["upper"] for r in self.intervals), "")
        return rows

    def to_dict(self):
        def clean(x):
            if isinstance(x, dict):
                return {k: clean(v) for k, v in x.items()}
            if isinstance(x, (list, tuple)):
                return [clean(v) for v in x]
            if isinstance(x, (float, np.floating)):
                return None if not math.isfinite(x) else float(x)
            if isinstance(x, (np.integer,)):
                return int(x)
            if isinstance(x, (np.bool_,)):
                return bool(x)
            return x
        return clean(dict(status=self.status, level=self.level, drop=self.drop, method="profile likelihood (pointwise; chi-square approximation)",
                          maximum=self.fit.loglik, intervals=self.intervals, better_point=self.better, checks=self.checks,
                          elapsed_s=self.elapsed, fit_settings_sha256=self.fit.settings_sha256, **({"r0": self.r0} if self.r0 is not None else {})))
