"""Maximum-likelihood fitting (fitting, step 4): a bounded, multi-start optimiser with a full record of what it did.

What is fitted is named in a settings dict: model parameters (`parameters`), initial values (`initial`, as 'I' for the initial value of I)
and every observation parameter marked "fit": true in the fit specification. Each fitted quantity has finite bounds, a starting value and a
scale. The search runs in an unconstrained space, u = logit(z), where z in (0, 1) is the position of the value between its bounds, measured
linearly ("linear", the default for fractions and for bounds that include 0 or span less than a factor of 10) or on a log scale ("log",
the default for positive rates spanning more than a factor of 10). The bounds can therefore never be crossed; a value whose best position is
exactly a bound is approached but not reached, and the result says that it sits at a bound.

Every start is recorded (where it began, where it ended, the log-likelihood at each, evaluations used, status), together with the seed, so a
fit can be repeated. Nelder-Mead is used (the objective is a simulation, so its gradient is noisy); each start is restarted from its best
point until it stops improving. Time budget, progress and cancel are honoured between evaluations: a stopped fit returns the best point
found so far and says so.
"""
import hashlib
import json
import math
import time

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logit
from scipy.stats import qmc

from . import settings as ST
from .units import parse_unit, UnitError

SCALES = ("log", "linear")
SETTING_KEYS = {"parameters", "initial", "n_starts", "seed", "time_budget_s", "max_evaluations"}
ENTRY_KEYS = {"min", "max", "start", "scale", "unit"}
BIG = 1e30
Z_EDGE = 1e-9


class FitError(ValueError):
    """The fit settings cannot be used; the message says what to fix."""


class _Stop(Exception):
    def __init__(self, why):
        self.why = why


class Free:
    """One fitted quantity: key (as the likelihood names it), kind ('parameter', 'initial' or 'observation'), bounds, start and scale."""

    def __init__(self, key, kind, lo, hi, start, scale):
        self.key, self.kind, self.lo, self.hi, self.start, self.scale = key, kind, float(lo), float(hi), float(start), scale

    def z(self, x):
        if self.scale == "log":
            z = (math.log(x) - math.log(self.lo)) / (math.log(self.hi) - math.log(self.lo))
        else:
            z = (x - self.lo) / (self.hi - self.lo)
        return min(max(z, Z_EDGE), 1 - Z_EDGE)

    def x(self, z):
        if self.scale == "log":
            x = math.exp(math.log(self.lo) + z * (math.log(self.hi) - math.log(self.lo)))
        else:
            x = self.lo + z * (self.hi - self.lo)
        return min(max(x, self.lo), self.hi)                                        # rounding can never carry a value past a bound

    def to_u(self, x):
        return float(logit(self.z(x)))

    def from_u(self, u):
        return self.x(float(expit(u)))

    def to_dict(self):
        return dict(key=self.key, kind=self.kind, min=self.lo, max=self.hi, start=self.start, scale=self.scale)


# ---------------------------------------------------------------------------------------------------- settings
def _entry(key, e, kind, model, default_bounds=None, default_start=None):
    if not isinstance(e, dict):
        raise FitError(f"{key}: give an object with 'min', 'max' and 'start' (for example {{\"min\": 0.1, \"max\": 2, \"start\": 0.5}}).")
    extra = sorted(set(e) - ENTRY_KEYS)
    if extra:
        raise FitError(f"{key}: unknown field {extra[0]!r}. Allowed: {', '.join(sorted(ENTRY_KEYS))}.")
    factor = 1.0
    if "unit" in e:
        try:
            factor = parse_unit(e["unit"], model.time_unit)[2]
        except UnitError as ex:
            raise FitError(f"{key}: {ex}") from None
    def get(name, default):
        if name in e:
            v = e[name]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                raise FitError(f"{key}: '{name}' must be a finite number.")
            return float(v) * factor
        return default
    lo = get("min", default_bounds[0] if default_bounds else None)
    hi = get("max", default_bounds[1] if default_bounds else None)
    if lo is None or hi is None:
        raise FitError(f"{key}: give 'min' and 'max'; a fitted quantity needs finite bounds.")
    if not lo < hi:
        raise FitError(f"{key}: 'min' ({lo:g}) must be below 'max' ({hi:g}).")
    start = get("start", default_start)
    if start is None:
        raise FitError(f"{key}: give a 'start' value.")
    if not lo <= start <= hi:
        raise FitError(f"{key}: the start value {start:g} is outside the bounds [{lo:g}, {hi:g}].")
    scale = e.get("scale")
    if scale is None:
        scale = "log" if lo > 0 and hi / lo >= 10 else "linear"
    if scale not in SCALES:
        raise FitError(f"{key}: 'scale' must be 'log' or 'linear'.")
    if scale == "log" and lo <= 0:
        raise FitError(f"{key}: a log scale needs 'min' above 0.")
    return Free(key, kind, lo, hi, start, scale)


def clean_settings(settings, likelihood):
    """Validate fit settings against a Likelihood. Returns (frees, options): the fitted quantities in a fixed order (model parameters,
    initial values, observation parameters) and the options (n_starts, seed, time_budget_s, max_evaluations)."""
    if not isinstance(settings, dict):
        raise FitError("The settings must be an object.")
    extra = sorted(set(settings) - SETTING_KEYS)
    if extra:
        raise FitError(f"Unknown setting {extra[0]!r}. Allowed: {', '.join(sorted(SETTING_KEYS))}.")
    m = likelihood.model
    frees = []
    for k, e in (settings.get("parameters") or {}).items():
        if k not in m.parameters:
            import difflib
            close = difflib.get_close_matches(k, list(m.parameters), n=1)
            raise FitError(f"'{k}' is not a parameter of the model." + (f" Did you mean '{close[0]}'?" if close else f" Parameters: {', '.join(m.parameters)}."))
        info = (m.param_info or {}).get(k) or {}
        lo, hi = info.get("min"), info.get("max")
        default = (lo, hi) if lo is not None and hi is not None else None
        frees.append(_entry(k, e, "parameter", m, default, float(m.parameters[k])))
    for c, e in (settings.get("initial") or {}).items():
        if c not in m.compartments:
            raise FitError(f"'{c}' is not a compartment of the model. Compartments: {', '.join(m.compartments)}.")
        frees.append(_entry(f"init:{c}", e, "initial", m, None, float(m.init[c])))
    for c in likelihood.spec["series"]:
        for key in ("reporting_fraction", "dispersion", "sigma"):
            p = c.get(key)
            if p and p["fit"]:
                scale = "log" if key == "sigma" and p["min"] > 0 else "linear"
                frees.append(Free(f"{c['name']}:{key}", "observation", p["min"], p["max"], p["start"], scale))
    o = likelihood.spec.get("origin")
    if o and o["fit"]:
        frees.append(Free("origin", "observation", o["min"], o["max"], o["start"], "linear"))
    if not frees:
        raise FitError("Nothing is set to be fitted. Add parameters or initial values, or mark an observation parameter with \"fit\": true.")
    opts = dict(n_starts=settings.get("n_starts", 8), seed=settings.get("seed", 1),
                time_budget_s=settings.get("time_budget_s", 600), max_evaluations=settings.get("max_evaluations", 600 * len(frees)))
    for k in ("n_starts", "seed", "max_evaluations"):
        if not isinstance(opts[k], int) or isinstance(opts[k], bool) or opts[k] < (1 if k != "seed" else 0):
            raise FitError(f"'{k}' must be a whole number" + (" of at least 1." if k != "seed" else " of at least 0."))
    if not isinstance(opts["time_budget_s"], (int, float)) or isinstance(opts["time_budget_s"], bool) or opts["time_budget_s"] <= 0:
        raise FitError("'time_budget_s' must be a positive number of seconds.")
    return frees, opts


def settings_sha256(frees, opts):
    """SHA-256 of what determines the result: the fitted quantities (bounds, starts, scales) and the numbers of starts, seed and evaluations."""
    body = dict(free=[f.to_dict() for f in frees], n_starts=opts["n_starts"], seed=opts["seed"], max_evaluations=opts["max_evaluations"])
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---------------------------------------------------------------------------------------------------- the fit
def _start_points(frees, n, seed):
    """Start 0 is the given starting values; the others are a Latin hypercube over the bounds (observation parameters are jittered around
    their start instead, because their default bounds are very wide)."""
    d = len(frees)
    zs = [[f.z(f.start) for f in frees]]
    if n > 1:
        lhs = qmc.LatinHypercube(d=d, seed=seed).random(n - 1)
        for row in lhs:
            z = []
            for f, r in zip(frees, row):
                z.append(min(max(f.z(f.start) + (r - 0.5) * 0.5, 0.05), 0.95) if f.kind == "observation" else 0.05 + 0.9 * r)
            zs.append(z)
    return [np.array([float(logit(zi)) for zi in z]) for z in zs]


def fit(likelihood, settings, progress=None, cancel=None):
    """Fit by maximum likelihood. `progress(start_index, n_starts, best_loglik, elapsed_s)` is called after each start; `cancel()` returning
    True stops the fit. Returns a FitResult."""
    frees, opts = clean_settings(settings, likelihood)
    t0 = time.perf_counter()
    counter = dict(n=0)

    def theta_of(u):
        return {f.key: f.from_u(ui) for f, ui in zip(frees, u)}

    def objective(u, track):
        if cancel is not None and cancel():
            raise _Stop("cancelled")
        if time.perf_counter() - t0 > opts["time_budget_s"]:
            raise _Stop("time budget")
        counter["n"] += 1
        ll = likelihood(theta_of(u))
        f = -ll if math.isfinite(ll) else BIG
        track["nfev"] += 1
        if f < track["f"]:
            track["f"], track["u"] = f, np.array(u, dtype=float)
        return f

    def simplex(u0, step=0.5):
        s = [np.array(u0, dtype=float)]
        for i in range(len(u0)):
            v = np.array(u0, dtype=float); v[i] += step; s.append(v)
        return np.array(s)

    starts, stopped = [], None
    for i, u0 in enumerate(_start_points(frees, opts["n_starts"], opts["seed"])):
        track = dict(f=BIG, u=None, nfev=0)
        rec = dict(index=i, start={f.key: f.from_u(ui) for f, ui in zip(frees, u0)}, status="failed")
        try:
            f0 = objective(u0, track)
            rec["start_loglik"] = -f0 if f0 < BIG else None
            best_prev, restarts = f0, 0
            while True:
                res = minimize(objective, track["u"] if track["u"] is not None else u0, args=(track,), method="Nelder-Mead",
                               options=dict(xatol=1e-7, fatol=1e-9, maxfev=max(opts["max_evaluations"] - track["nfev"], 1),
                                            initial_simplex=simplex(track["u"] if track["u"] is not None else u0), adaptive=len(frees) > 2))
                restarts += 1
                improved = best_prev - track["f"] > 1e-6
                best_prev = track["f"]
                if track["nfev"] >= opts["max_evaluations"]:
                    rec["status"] = "maximum evaluations"
                    break
                if not improved or restarts >= 6:
                    rec["status"] = "converged" if not improved else "restart limit"
                    break
        except _Stop as s:
            stopped = s.why
            rec["status"] = f"stopped ({s.why})"
        rec["nfev"] = track["nfev"]
        if track["u"] is not None and track["f"] < BIG:
            rec["end"] = {f.key: f.from_u(ui) for f, ui in zip(frees, track["u"])}
            rec["loglik"] = -track["f"]
            rec["u_end"] = [float(x) for x in track["u"]]
        else:
            rec["status"] = rec["status"] if stopped else "failed: the model could not be simulated at any point tried"
        starts.append(rec)
        if progress is not None:
            ok = [s["loglik"] for s in starts if "loglik" in s]
            progress(i, opts["n_starts"], max(ok) if ok else None, time.perf_counter() - t0)
        if stopped:
            break
    return FitResult(likelihood, frees, opts, starts, stopped, time.perf_counter() - t0)


CONVERGED_DECREMENT = 0.05          # log-likelihood units; the profile threshold for a 95 % interval is 1.92
FULL_HESSIAN_MAX = 8                # more free quantities than this: the curvature uses its diagonal only


def _convergence(f, u):
    """Is the optimum converged? f is minus the log-likelihood on the search scale, u the optimum.
    A fixed finite-difference step with an absolute threshold fails falsely when the data are so informative that the
    likelihood is sharper than the step (found on the Althaus Ebola fits: the 'gradient' fell by 100 for each tenfold smaller step).
    So each coordinate gets a step of a tenth of its own standard deviation (from the curvature), and convergence is judged by
    the Newton decrement g' H^-1 g / 2: the log-likelihood the remaining gradient could still gain. Directions with no usable
    curvature (flat or at a bound) fall back to the old rule, an absolute gradient component below 0.1.
    Returns (largest gradient component at the adaptive step, Newton decrement, a note)."""
    n, f0 = len(u), f(u)
    E = np.eye(n)
    h = np.empty(n)
    for i in range(n):
        d = (f(u + 1e-3 * E[i]) - 2 * f0 + f(u - 1e-3 * E[i])) / 1e-6
        h[i] = 1e-3 if not (d > 1e-6) else float(np.clip(0.1 / math.sqrt(d), 1e-6, 1e-3))
    g = np.array([(f(u + h[i] * E[i]) - f(u - h[i] * E[i])) / (2 * h[i]) for i in range(n)])
    H = np.zeros((n, n))
    for i in range(n):
        H[i, i] = (f(u + h[i] * E[i]) - 2 * f0 + f(u - h[i] * E[i])) / h[i] ** 2
    if n <= FULL_HESSIAN_MAX:
        for i in range(n):
            for j in range(i):
                a, b = h[i] * E[i], h[j] * E[j]
                H[i, j] = H[j, i] = (f(u + a + b) - f(u + a - b) - f(u - a + b) + f(u - a - b)) / (4 * h[i] * h[j])
    gmax = float(np.max(np.abs(g)))
    w, V = np.linalg.eigh(H)
    top = float(np.max(np.abs(w))) if n else 0.0
    if n and w.min() < -1e-6 * max(top, 1.0) and top > 0:
        return gmax, float("inf"), "the curvature is negative in some direction (not a maximum)"
    usable = w > 1e-8 * max(top, 1.0)
    gc = V.T @ g
    decrement = 0.5 * float(np.sum(gc[usable] ** 2 / w[usable])) if usable.any() else 0.0
    flat = ~usable
    if flat.any():
        worst = float(np.max(np.abs(gc[flat])))
        if worst >= 0.1:
            return gmax, float("inf"), f"a flat direction still has a gradient of {worst:.1e}"
        return gmax, decrement, f"{int(flat.sum())} flat direction(s) with a gradient under 0.1"
    return gmax, decrement, "curvature " + ("full" if n <= FULL_HESSIAN_MAX else "diagonal only")


class FitResult:
    """The outcome of a fit: the best point, every start, the checks, and what is needed to repeat it."""

    def __init__(self, likelihood, frees, opts, starts, stopped, elapsed):
        self.likelihood, self.frees, self.opts, self.starts, self.elapsed = likelihood, frees, opts, starts, elapsed
        self.status = "complete" if not stopped else f"stopped: {stopped}"
        done = [s for s in starts if "loglik" in s]
        self.best = max(done, key=lambda s: s["loglik"]) if done else None
        self.loglik = self.best["loglik"] if self.best else None
        self.theta = dict(self.best["end"]) if self.best else None
        self.n_free = len(frees)
        self.settings_sha256 = settings_sha256(frees, opts)
        self.at_bound, self.gradient_max, self.n_at_best, self.checks = [], None, 0, []
        self.newton_decrement, self.convergence_note = None, ""
        if self.best:
            self._diagnose()

    def _diagnose(self):
        ll, frees, best = self.likelihood, self.frees, self.best
        u = np.array(best["u_end"])
        def f(v):
            val = ll({fr.key: fr.from_u(x) for fr, x in zip(frees, v)})
            return -val if math.isfinite(val) else BIG
        self.gradient_max, self.newton_decrement, self.convergence_note = _convergence(f, u)
        for fr, x in zip(frees, u):
            z = float(expit(x))
            if z < 1e-3 or z > 1 - 1e-3:
                self.at_bound.append(dict(key=fr.key, side="lower" if z < 0.5 else "upper", bound=fr.lo if z < 0.5 else fr.hi))
        self.n_at_best = sum(1 for s in self.starts if "loglik" in s and abs(s["loglik"] - best["loglik"]) < 1e-3
                             and np.max(np.abs(np.array(s["u_end"]) - u)) < 0.05)
        starts_ll = [s["start_loglik"] for s in self.starts if s.get("start_loglik") is not None]
        again = ll(self.theta)
        self.checks = [
            _row("start_not_better", "The reported optimum is not worse than any starting point",
                 not starts_ll or best["loglik"] >= max(starts_ll) - 1e-9, f"best {best['loglik']:.6f}, best start {max(starts_ll):.6f}" if starts_ll else "no start evaluated"),
            _row("reevaluate", "Evaluating the likelihood again at the reported values gives the recorded value",
                 abs(again - best["loglik"]) <= 1e-9 * max(1.0, abs(best["loglik"])), f"{again:.9f} against {best['loglik']:.9f}"),
            _row("gradient", f"The optimum is converged: the gradient that remains would improve the log-likelihood by less than {CONVERGED_DECREMENT:g} (expected gain of one Newton step)",
                 self.newton_decrement is not None and self.newton_decrement < CONVERGED_DECREMENT,
                 f"expected gain {self.newton_decrement:.1e}; {self.convergence_note}" + (f"; at a bound: {', '.join(b['key'] for b in self.at_bound)}" if self.at_bound else "")),
        ]

    def agreement_note(self):
        n = len([s for s in self.starts if "loglik" in s])
        if not self.best or n < 2:
            return None
        if self.n_at_best == n:
            return f"All {n} starts ended at the same point."
        return (f"{self.n_at_best} of {n} starts ended at the best point; the others ended elsewhere, so the likelihood may have more than "
                "one optimum or a flat direction. See the individual starts.")

    def to_dict(self):
        def clean(x):
            if isinstance(x, dict):
                return {k: clean(v) for k, v in x.items() if k != "u_end"}
            if isinstance(x, (list, tuple)):
                return [clean(v) for v in x]
            if isinstance(x, (float, np.floating)):
                return None if not math.isfinite(x) else float(x)
            return x
        ll = self.likelihood
        return clean(dict(status=self.status, loglik=self.loglik, best=self.theta, n_free=self.n_free, n_observations=ll.n_observations,
                          free=[f.to_dict() for f in self.frees], options=self.opts, starts=self.starts, n_starts_at_best=self.n_at_best,
                          at_bound=self.at_bound, gradient_max=self.gradient_max, newton_decrement=self.newton_decrement, convergence_note=self.convergence_note, checks=self.checks, agreement=self.agreement_note(),
                          elapsed_s=self.elapsed, settings_sha256=self.settings_sha256, spec_sha256=ll.spec_sha256,
                          data_sha256=ll.data.data_sha256, model_sha256=ll.model.hash))


def _row(key, name, ok, detail):
    return dict(key=key, name=name, status="pass" if ok else "FAIL", detail=detail)
