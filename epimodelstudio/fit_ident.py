"""Local identifiability of a fit (fitting, step 7a): can the fitted quantities be told apart from the data this design provides?

The question is asked of the model's EXPECTED observed values (the curve the fit tries to match), at the fitted values and at random points
inside the bounds. For every fitted quantity that changes the expected curve (model parameters, initial values, reporting fractions) the
sensitivity of the logarithm of every expected value is computed by central differences on the optimiser's own position scale (position
between the bounds, linear or log), with one Richardson step to remove the leading error. The singular values of that matrix say how many
independent directions the data can see:
- a singular value that is zero (below `IDENT.tol` times the largest) means a combination of quantities that does not change the expected
  curve to first order: those quantities are CONFOUNDED at that point, and the direction is reported;
- a smaller ratio above the tolerance is only a number (the weakest direction at the estimate), because many well-posed fits have a ratio of a
  few hundredths and the width of the interval is what the profile likelihood (fit_profile) measures.

What this is and is not (stated in the result):
- It is a numerical, LOCAL and GENERIC check (CHECKED NUMERICALLY), at the points it tried, with the noise-free expected curve. It is not a
  proof of structural identifiability: a model confounded only on a thin set of points, or identifiable only through a feature the sampled
  points do not reach, can be missed or flagged wrongly. A global, symbolic answer needs a package built for that (a later, separate step).
- It does not cover noise parameters (dispersion, sigma): they change the spread, not the expected curve.
- It uses the observation design the fit specification describes (which series, which dates, which anchor and period), so it can also be run
  BEFORE fitting, to ask whether the design can separate the quantities at all.
"""
import math
import time

import numpy as np

from .fit_opt import FitError
from .settings import IDENT

LABEL = "CHECKED NUMERICALLY"
STATEMENT = ("Local and generic check on the model's expected curve at the points tried: it says which combinations of the fitted quantities the "
             "data design cannot separate, not that the model is structurally identifiable. Noise parameters are not covered.")


class _Stop(Exception):
    def __init__(self, why):
        self.why = why


def _covers(f):
    """Quantities that change the expected curve."""
    return f.kind in ("parameter", "initial") or f.key.endswith(":reporting_fraction") or f.key == "origin"


def _direction(frees, v, floor=0.2):
    """Loadings of a unit direction on the position scale, largest first, small ones dropped."""
    v = np.asarray(v, dtype=float)
    top = float(np.max(np.abs(v))) or 1.0
    items = [dict(key=f.key, loading=float(x)) for f, x in zip(frees, v) if abs(x) / top >= floor]
    return sorted(items, key=lambda d: -abs(d["loading"]))


class IdentPoint:
    def __init__(self, z, ratio, singular, rank, deficiency, weakest, directions):
        self.z, self.ratio, self.singular, self.rank, self.deficiency = z, ratio, singular, rank, deficiency
        self.weakest, self.directions = weakest, directions

    def to_dict(self):
        return dict(rank=self.rank, deficiency=self.deficiency, ratio=self.ratio, singular_values=self.singular,
                    weakest_direction=self.weakest, confounded_directions=self.directions)


def identify(likelihood, frees, theta=None, n_points=None, seed=1, time_budget_s=300.0, progress=None, cancel=None):
    """Local identifiability test. `frees` are the fitted quantities (from `fit_opt.clean_settings`, or `fit.frees`); `theta` is the point to
    test first (the fitted values, labelled 'estimate'); without it only the random points are used. Returns an IdentResult."""
    cfg = IDENT
    n_points = cfg["n_points"] if n_points is None else n_points
    if not isinstance(n_points, int) or isinstance(n_points, bool) or n_points < 0:
        raise FitError("'n_points' must be a whole number, 0 or more.")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise FitError("'seed' must be a whole number.")
    tested = [f for f in frees if _covers(f)]
    skipped = [f.key for f in frees if not _covers(f)]
    if not tested:
        raise FitError("None of the fitted quantities changes the expected curve (noise parameters are not covered by this check).")
    base = dict(theta or {})
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    notes = []
    if skipped:
        notes.append(f"Not covered: {', '.join(skipped)} (they change the spread of the data, not the expected curve).")

    def theta_at(z):
        t = dict(base)
        t.update({f.key: f.x(float(a)) for f, a in zip(tested, z)})
        return t

    def expected(z):
        p = likelihood.predict(theta_at(z))
        if p is None:
            return None
        v = np.concatenate([np.asarray(a, dtype=float)[np.isfinite(a)] for a in p.values()])
        return v if v.size and np.all(v > 0) else None

    def jacobian(z0, h):
        cols = []
        for i in range(len(z0)):
            e = np.zeros_like(z0); e[i] = h
            d = []
            for step in (h, h / 2):
                a, b = expected(z0 + e * (step / h)), expected(z0 - e * (step / h))
                if a is None or b is None:
                    return None
                d.append((np.log(a) - np.log(b)) / (2 * step))
            cols.append((d[1], d[0]))
        fine = np.array([(4 * c[0] - c[1]) / 3 for c in cols]).T
        coarse = np.array([c[1] for c in cols]).T
        return fine, coarse

    def analyse(z, label):
        z = np.clip(np.asarray(z, dtype=float), cfg["edge"], 1 - cfg["edge"])
        out = jacobian(z, cfg["step"])
        if out is None:
            return None, None
        J, J1 = out
        if J.shape[0] < 1 or not np.all(np.isfinite(J)):
            return None, None
        _, s, vt = np.linalg.svd(J, full_matrices=True)
        k = len(tested)
        sv = np.zeros(k); sv[:len(s)] = s
        top = sv[0] if sv[0] > 0 else 1.0
        ratio = float(sv[-1] / top)
        rank = int(np.sum(sv / top > cfg["tol"]))
        deficient = [vt[i] for i in range(rank, k)]
        pt = IdentPoint([float(a) for a in z], ratio, [float(a) for a in sv], rank, k - rank,
                        dict(ratio=ratio, direction=_direction(tested, vt[k - 1])), [_direction(tested, v) for v in deficient])
        gap = float(np.max(np.abs(J - J1)) / (np.max(np.abs(J)) or 1.0))
        return pt, gap

    points, gaps, labels = [], [], []
    if theta is not None:
        z0 = [f.z(base[f.key]) if f.key in base else f.z(f.start) for f in tested]
        if any(a < cfg["edge"] or a > 1 - cfg["edge"] for a in z0):
            notes.append(f"A fitted value lies within {cfg['edge']:g} of a bound (in position); the sensitivities at the estimate were taken that far inside it.")
        pt, gap = analyse(z0, "estimate")
        if pt is None:
            raise FitError("The model could not be simulated at the given values, or an expected value was zero, so sensitivities could not be computed there.")
        points.append(pt); gaps.append(gap); labels.append("estimate")
    tries, valid_random, dropped = 0, 0, 0
    try:
        while valid_random < n_points and tries < 4 * n_points + 4:
            if cancel and cancel():
                raise _Stop("cancelled")
            if time.perf_counter() - t0 > time_budget_s:
                raise _Stop("time budget reached")
            tries += 1
            z = rng.uniform(cfg["z_low"], cfg["z_high"], len(tested))
            pt, gap = analyse(z, "random")
            if pt is None:
                continue
            if gap is not None and gap >= cfg["consistency_tol"]:
                dropped += 1                                    # expected values too close to zero for stable derivatives; not used
                continue
            valid_random += 1
            points.append(pt); gaps.append(gap); labels.append("random")
            if progress:
                progress(dict(done=valid_random, total=n_points))
        stopped = None
    except _Stop as e:
        stopped = e.why
    if dropped:
        notes.append(f"{dropped} random point(s) were left out because the derivatives from two step sizes disagreed by 1 % or more there "
                     "(usually expected values very close to zero); they are not used in the result.")
    return IdentResult(likelihood, tested, points, labels, gaps, notes, stopped, tries, n_points, theta is not None, time.perf_counter() - t0)


class IdentResult:
    def __init__(self, likelihood, tested, points, labels, gaps, notes, stopped, tries, n_asked, has_estimate, elapsed):
        self.likelihood, self.tested, self.points, self.labels = likelihood, tested, points, labels
        self.notes, self.elapsed, self.has_estimate = list(notes), elapsed, has_estimate
        self.status = "complete" if not stopped else f"stopped: {stopped}"
        self.label, self.statement = LABEL, STATEMENT
        k = len(tested)
        self.n_quantities = k
        self.n_rows = int(sum(len(np.asarray(a)[np.isfinite(a)]) for a in likelihood.predict({}).values())) if likelihood.predict({}) is not None else None
        rnd = [p for p, l in zip(points, labels) if l == "random"]
        self.n_random = len(rnd)
        self.estimate = points[0] if has_estimate and points else None
        defs = [p.deficiency for p in points]
        if not points:
            self.verdict, self.deficiency = "NOT RUN", None
        elif min(defs) > 0:
            self.verdict, self.deficiency = "CONFOUNDED", min(defs)
        elif max(defs) > 0:
            self.verdict, self.deficiency = "CONFOUNDED AT SOME POINTS", max(defs)
        else:
            self.verdict, self.deficiency = "NO EXACT CONFOUNDING FOUND", 0
        use = rnd or points
        self.weakest_ratio_median = float(np.median([p.ratio for p in use])) if use else None
        self.weakest_ratio_min = float(min(p.ratio for p in use)) if use else None
        if self.n_rows is not None and self.n_rows < k:
            self.notes.append(f"There are {self.n_rows} expected values and {k} fitted quantities, so at least {k - self.n_rows} combination(s) cannot be separated whatever the model.")
        if len(rnd) < IDENT["min_valid_points"]:
            self.notes.append(f"Only {len(rnd)} random point(s) could be simulated (at least {IDENT['min_valid_points']} wanted), so the 'generic' statement is weak.")
        self.checks = [
            _row("estimate_done", "The sensitivities were computed at the fitted values" if has_estimate else "The sensitivities were computed at the sampled points",
                 bool(points), f"{len(points)} point(s)"),
            _row("step_consistency", "Derivatives from two step sizes agree (their largest relative difference is under 1 %)",
                 bool(gaps) and max(gaps) < IDENT["consistency_tol"], f"largest difference {max(gaps):.1e}" if gaps else "no point"),
            _row("enough_points", f"At least {IDENT['min_valid_points']} random points could be used", len(rnd) >= IDENT["min_valid_points"], f"{len(rnd)} of {n_asked} asked for ({tries} tried)"),
        ]

    def describe(self):
        k = self.n_quantities
        names = ", ".join(f.key for f in self.tested)
        if self.verdict == "CONFOUNDED":
            ds = (self.estimate or self.points[0]).directions
            order = [f.key for f in self.tested]
            parts = [" and ".join(sorted((d["key"] for d in dd), key=order.index)) for dd in ds]
            return (f"{LABEL}: of {k} fitted quantities ({names}) the data design separates {k - self.deficiency} combination(s); "
                    f"{self.deficiency} cannot be separated. The confounded group: {'; '.join(parts)}. Moving along it leaves the expected curve unchanged to first order.")
        if self.verdict == "CONFOUNDED AT SOME POINTS":
            return (f"{LABEL}: the {k} fitted quantities ({names}) are separable at most points tried, but confounded at {sum(1 for p in self.points if p.deficiency)} "
                    f"of {len(self.points)}; see the points.")
        if self.verdict == "NO EXACT CONFOUNDING FOUND":
            w = self.estimate or self.points[0]
            order = [f.key for f in self.tested]
            d = " and ".join(sorted((x["key"] for x in w.weakest["direction"]), key=order.index))
            return (f"{LABEL}: no combination of the {k} fitted quantit{'y' if k == 1 else 'ies'} ({names}) leaves the expected curve unchanged at the {len(self.points)} point(s) tried. "
                    f"The weakest direction involves {d}; its sensitivity is {w.ratio:.1e} of the strongest. A small ratio means wide intervals: see the profile intervals.")
        return "Not run."

    def to_dict(self):
        return dict(label=self.label, statement=self.statement, status=self.status, verdict=self.verdict, deficiency=self.deficiency,
                    quantities=[f.key for f in self.tested], n_expected_values=self.n_rows, tolerance=IDENT["tol"], step=IDENT["step"],
                    n_points=len(self.points), n_random=self.n_random,
                    estimate=self.estimate.to_dict() if self.estimate else None,
                    points=[dict(where=l, **p.to_dict()) for p, l in zip(self.points, self.labels)],
                    weakest_ratio_median=self.weakest_ratio_median, weakest_ratio_min=self.weakest_ratio_min,
                    notes=self.notes, checks=self.checks, description=self.describe(), elapsed_s=self.elapsed)


def identify_fit(fit, **kw):
    """Run the test at the fitted values of a FitResult (the fitted quantities that change the expected curve)."""
    if fit.best is None:
        raise FitError("There is no fitted optimum to test.")
    return identify(fit.likelihood, fit.frees, theta=fit.theta, **kw)


def _row(key, name, ok, detail):
    return dict(key=key, name=name, status="pass" if ok else "FAIL", detail=detail)
