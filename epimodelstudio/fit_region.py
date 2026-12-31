"""Parameter sets inside the likelihood region, bands on the fitted curve, and R0 over those sets (fitting, step 6).

The region is the set of parameter vectors whose log-likelihood is within chi2(level, k)/2 of the maximum, k being the number of fitted
quantities (a JOINT region: it is larger than the pointwise intervals of fit_profile). Sets are drawn from it by hit-and-run in the position
space of the optimiser (each quantity as a position between its bounds, linear or log): from the current point a random direction is chosen,
the stretch of that line that stays inside the region is found by bisection, and a point is drawn uniformly from it. The chain starts at the
estimate, discards a burn-in and keeps every `thin`-th point; the sets are therefore correlated, and uniform over the part of the region
reachable by straight lines from the estimate (a region with separate pieces is not fully explored).

What the results are and are not:
- The band is the lowest and highest EXPECTED value over the sampled sets at each time. It describes where the model curve could lie given
  the parameter uncertainty. It is not a prediction interval for the data: observations scatter around the expected value by the noise, so
  many data points lie outside the band, as they should.
- `prediction_bands` adds a predictive band: for each set, observations are drawn from the noise model around the expected curve, and the band is the
  central `level` share of all draws pooled over the sets. It says where new data like these could fall, given both the parameter uncertainty and
  the observation noise. The sets are uniform over the region, not weighted by likelihood, so this is an approximate predictive band, not a
  frequentist prediction interval with guaranteed coverage.
- Because the sets are sampled, the band is an inner estimate: the true envelope of the region can be a little wider. The number of sets is
  reported.
- R0 over the sets gives a range in the same way (inner estimate, the number of sets stated). It is the R0 of the engine's next-generation
  matrix at each set; when the model has a continuum of disease-free states it is the control number at the initial state.
"""
import math
import time

import numpy as np
from scipy.stats import chi2

from . import analysis as A
from .fit_opt import BIG, FitError

TOL = 1e-4                    # bisection tolerance as a fraction of the chord length already found
MAX_BACKOFF = 30


class _Stop(Exception):
    def __init__(self, why):
        self.why = why


def region_drop(level, k):
    if not isinstance(level, (int, float)) or isinstance(level, bool) or not 0.5 <= level < 1:
        raise FitError("'level' must be a number from 0.5 up to (not including) 1, for example 0.95.")
    return float(chi2.ppf(level, k)) / 2.0


def sample_region(fit, level=0.95, n_sets=200, seed=1, burn=10, thin=2, time_budget_s=600.0, progress=None, cancel=None):
    """Draw `n_sets` parameter sets from the joint likelihood region of a FitResult. Returns a RegionSample (the estimate is its first set)."""
    if fit.best is None:
        raise FitError("There is no fitted optimum: the fit found no point where the model could be simulated.")
    for name, v, lo in (("n_sets", n_sets, 1), ("burn", burn, 0), ("thin", thin, 1), ("seed", seed, 0)):
        if not isinstance(v, int) or isinstance(v, bool) or v < lo:
            raise FitError(f"'{name}' must be a whole number of at least {lo}.")
    frees, ll = fit.frees, fit.likelihood
    k = len(frees)
    drop = region_drop(level, k)
    thr = fit.loglik - drop
    rng = np.random.default_rng(seed)
    t0 = time.perf_counter()
    counter = dict(n=0)

    def theta_of(z):
        return {f.key: f.x(float(zi)) for f, zi in zip(frees, z)}

    def f(z):
        if cancel is not None and cancel():
            raise _Stop("cancelled")
        if time.perf_counter() - t0 > time_budget_s:
            raise _Stop("time budget")
        counter["n"] += 1
        v = ll(theta_of(z))
        return v if math.isfinite(v) else -BIG

    z = np.array([fr.z(fit.theta[fr.key]) for fr in frees], dtype=float)
    sets = [dict(theta=theta_of(z), loglik=float(fit.loglik))]
    stopped, step = None, 0
    try:
        while len(sets) < n_sets + 1:
            d = rng.standard_normal(k)
            d /= np.linalg.norm(d)
            reach = []
            for sgn in (1.0, -1.0):
                dd = sgn * d
                with np.errstate(divide="ignore", invalid="ignore"):
                    lim = np.where(dd > 0, (1.0 - z) / dd, np.where(dd < 0, (0.0 - z) / dd, np.inf))
                s_box = float(np.min(lim))
                if s_box <= 0:
                    reach.append(0.0)
                    continue
                if f(np.clip(z + s_box * dd, 0, 1)) >= thr:
                    reach.append(s_box)
                    continue
                a, b = 0.0, s_box
                for _ in range(100):
                    if a > 0 and (b - a) <= TOL * a:
                        break
                    m = 0.5 * (a + b)
                    a, b = (m, b) if f(np.clip(z + m * dd, 0, 1)) >= thr else (a, m)
                reach.append(a)
            s = rng.uniform(-reach[1], reach[0])
            for _ in range(MAX_BACKOFF):
                zn = np.clip(z + s * d, 0, 1)
                v = f(zn)
                if v >= thr:
                    break
                s *= 0.5
            else:
                zn, v = z, f(z)
            z = zn
            step += 1
            if step > burn and (step - burn) % thin == 0:
                sets.append(dict(theta=theta_of(z), loglik=float(v)))
                if progress is not None:
                    progress(len(sets) - 1, n_sets, time.perf_counter() - t0)
    except _Stop as s:
        stopped = s.why
    return RegionSample(fit, sets, level, drop, k, seed, burn, thin, counter["n"], stopped, time.perf_counter() - t0)


class RegionSample:
    def __init__(self, fit, sets, level, drop, k, seed, burn, thin, n_evals, stopped, elapsed):
        self.fit, self.sets, self.level, self.drop, self.k = fit, sets, level, drop, k
        self.seed, self.burn, self.thin, self.n_evals, self.elapsed = seed, burn, thin, n_evals, elapsed
        self.status = "complete" if not stopped else f"stopped: {stopped}"
        self.n_sets = len(sets) - 1                                                  # not counting the estimate
        lls = [s["loglik"] for s in sets]
        self.checks = [dict(key="inside_region", name="Every sampled set has a log-likelihood inside the region",
                            status="pass" if min(lls) >= fit.loglik - drop - 1e-9 else "FAIL",
                            detail=f"lowest {min(lls):.4f}, threshold {fit.loglik - drop:.4f}")]

    def spread(self):
        """Per fitted quantity: lowest, highest and median value over the sets (the estimate included)."""
        out = {}
        for fr in self.fit.frees:
            v = np.array([s["theta"][fr.key] for s in self.sets])
            out[fr.key] = dict(min=float(v.min()), max=float(v.max()), median=float(np.median(v)))
        return out

    def description(self):
        return (f"{self.n_sets} parameter sets drawn by hit-and-run from the joint {100 * self.level:g} % likelihood region (log-likelihood within "
                f"{self.drop:.3f} of the maximum, chi-square with {self.k} d.f.), seed {self.seed}, burn-in {self.burn}, every {self.thin}th kept; "
                "the band is the lowest and highest expected value over these sets, so it is an inner estimate of the region's envelope.")

    def bands(self, n=120, extend=0.0, cancel=None, predictive=True):
        """Lowest and highest expected value at each time over the sets, with the estimate's curve. Returns a dict (JSON-ready)."""
        ll = self.fit.likelihood
        best = ll.curve(self.sets[0]["theta"], n, extend)
        if best is None:
            raise FitError("The model could not be simulated at the estimate.")
        lo = {k: v.copy() for k, v in best["series"].items()}
        hi = {k: v.copy() for k, v in best["series"].items()}
        used = 0
        for s in self.sets[1:]:
            if cancel is not None and cancel():
                break
            c = ll.curve(s["theta"], n, extend)
            if c is None:
                continue
            used += 1
            for k, v in c["series"].items():
                lo[k] = np.minimum(lo[k], v)
                hi[k] = np.maximum(hi[k], v)
        t = best["times"]
        pred, n_draws = self.prediction_bands(n, extend, cancel=cancel) if predictive else ({}, 0)
        return dict(kind="band for the expected value (not a prediction interval for the data)", level=self.level, n_sets=used,
                    time_unit=ll.model.time_unit, times=[float(x) for x in t],
                    series={k: dict(estimate=[float(x) for x in best["series"][k]], lower=[float(x) for x in lo[k]], upper=[float(x) for x in hi[k]],
                                    **({"predictive_lower": pred[k]["lower"], "predictive_upper": pred[k]["upper"]} if k in pred else {}))
                            for k in best["series"]}, description=self.description(),
                    **(dict(predictive=dict(level=self.level, n_draws=n_draws, kind="band for new observations: parameter uncertainty and observation noise (approximate, not a prediction interval with guaranteed coverage)"))
                       if pred else {}))

    def prediction_bands(self, n=120, extend=0.0, draws=20, seed=None, cancel=None):
        """Where new observations could fall: per series and time, the central `level` share of noisy draws pooled over the sets (see the module
        text). `draws` noisy values are made from each set. Returns {name: dict(lower=[..], upper=[..])} and the number of draws used."""
        ll = self.fit.likelihood
        rng = np.random.default_rng(self.seed + 7919 if seed is None else seed)
        pooled, used = {}, 0
        a = (1.0 - self.level) / 2.0
        for s in self.sets:
            if cancel is not None and cancel():
                break
            c = ll.curve(s["theta"], n, extend)
            if c is None:
                continue
            used += 1
            for spec in ll.spec["series"]:
                nm = spec["name"]
                if nm not in c["series"]:
                    continue
                mu = np.asarray(c["series"][nm], dtype=float)
                pooled.setdefault(nm, []).append(draw_noise(rng, spec["noise"], mu, draws,
                                                            dispersion=ll.obs_value(spec, "dispersion", s["theta"]) if "dispersion" in spec else None,
                                                            sigma=ll.obs_value(spec, "sigma", s["theta"]) if "sigma" in spec else None,
                                                            scale=spec.get("scale", "identity")))
        out = {}
        for nm, blocks in pooled.items():
            y = np.concatenate(blocks, axis=0)                                           # (draws x sets) x times
            out[nm] = dict(lower=[float(v) for v in np.quantile(y, a, axis=0)], upper=[float(v) for v in np.quantile(y, 1.0 - a, axis=0)])
        return out, used * draws

    def r0(self, model_r0=None):
        """Range of R0 over the sets. `model_r0` is the callable from `r0_function(model)`; pass it to avoid recomputing the symbolic step."""
        fn = model_r0 if model_r0 is not None else r0_function(self.fit.likelihood.model)
        if fn is None:
            return dict(available=False, reason="R0 has no numeric form for this model (it is 0 to first order, or its computation did not finish).")
        vals = []
        for s in self.sets:
            try:
                v = float(fn(s["theta"]))
            except (ZeroDivisionError, ValueError, FloatingPointError, np.linalg.LinAlgError):
                continue
            if math.isfinite(v):
                vals.append(v)
        if not vals:
            return dict(available=False, reason="R0 could not be evaluated at any sampled set.")
        v = np.array(vals)
        return dict(available=True, estimate=float(fn(self.sets[0]["theta"])), lower=float(v.min()), upper=float(v.max()), median=float(np.median(v)),
                    n_sets=len(vals), fraction_above_one=float(np.mean(v > 1.0)), level=self.level, description=self.description(),
                    note=("range over sampled sets, an inner estimate of the range over the whole region; " + (
                          "control number at the initial state (the disease-free state is a continuum)" if getattr(fn, "free", False) else "R0 from the next-generation matrix")))

    def to_dict(self, bands=True, r0=True):
        d = dict(status=self.status, level=self.level, drop=self.drop, k=self.k, n_sets=self.n_sets, seed=self.seed, burn=self.burn, thin=self.thin,
                 n_evaluations=self.n_evals, description=self.description(), spread=self.spread(), checks=self.checks, elapsed_s=self.elapsed,
                 fit_settings_sha256=self.fit.settings_sha256)
        if bands:
            d["bands"] = self.bands()
        if r0:
            d["r0"] = self.r0()
        return d


def draw_noise(rng, noise, mu, draws, dispersion=None, sigma=None, scale="identity"):
    """`draws` observations for each expected value in `mu` (an array of times), from the same noise model as the likelihood. Shape (draws, len(mu))."""
    mu = np.maximum(np.asarray(mu, dtype=float), 0.0)
    shape = (int(draws), mu.size)
    if noise == "poisson":
        return rng.poisson(mu, size=shape).astype(float)
    if noise == "negbin":
        phi = float(dispersion)
        if phi < 1e-8:
            return rng.poisson(mu, size=shape).astype(float)
        k = 1.0 / phi                                                                 # variance mu + mu^2 / k
        lam = rng.gamma(k, np.maximum(mu, 1e-12) / k, size=shape)
        return rng.poisson(lam).astype(float)
    if noise == "gaussian":
        z = np.where(np.isfinite(mu), (mu if scale == "identity" else np.sqrt(mu) if scale == "sqrt" else np.log1p(mu)), 0.0)
        z = z + rng.normal(0.0, float(sigma), size=shape)
        y = z if scale == "identity" else np.maximum(z, 0.0) ** 2 if scale == "sqrt" else np.expm1(z)
        return np.maximum(y, 0.0)
    raise ValueError(f"Unknown noise {noise!r}.")


def r0_function(model):
    """A callable theta -> R0 for a model, from the engine's next-generation matrix, or None when R0 is 0 to first order or has no numeric
    form. `theta` may name model parameters and 'init:<compartment>' (used when the disease-free state depends on the initial state).
    The attribute `free` tells whether the control number is meant (a continuum of disease-free states)."""
    try:
        dfe, free = A.dfe(model)
        ng = A.ngm(model, dfe)
    except Exception:
        return None
    if ng.get("zero"):
        return None
    xs = [model.x[c] for c in model.compartments]
    ps = list(model.p.values())
    try:
        f = A.lam(xs + ps, ng["R0"])
    except Exception:
        return None

    def fn(theta):
        theta = theta or {}
        x = [float(theta.get(f"init:{c}", model.init[c])) for c in model.compartments]
        p = [float(theta.get(k, model.parameters[k])) for k in model.p]
        return float(np.real(f(*x, *p)))
    fn.free = bool(free)
    return fn
