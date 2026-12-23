"""Observation model and likelihood for fitting (fitting, step 3).

An observation model says how model quantities become the numbers in a data file:
  quantity            a compartment, or a sum of compartments written `I+R+D` (a stock, read at the time of the observation), `new_infections` (a flow, added up over the reporting
                      period) or `cumulative_new_infections` (a running count since model time zero, plus an optional baseline);
  reporting fraction  the share of the model quantity that appears in the data (fixed, or fitted);
  noise               Poisson, negative binomial (variance mu + phi mu^2, phi fitted or fixed) or Gaussian on a stated scale (identity,
                      square root or log(1 + y); sigma fitted or fixed, on that scale).
The settings live in a fit specification (a plain dict, hashed with `spec_sha256`), not in the model file, so the same model can be fitted
to different data without changing its hash.

Conventions: new infections are the flows flagged as new infections that end in one population (a host-vector model needs the population
named); the reporting period of a flow series is, by default, the regular spacing of the data and must be stated when the spacing is
irregular; a row's time is the START of its reporting period (`anchor` "start") or its END ("end"; rows whose period begins before
model time zero are then left out and the result says so). The anchor of a new-infection series has NO default: the researcher must state it
(decision 18 Dec 2026), and `Likelihood.reading()` says in words how each row was read so that it can be confirmed. Likelihoods on different scales or with different noise families are not
comparable, so AIC may be compared only between fits with the same noise family and scale to the same data.
"""
import difflib
import hashlib
import json
import math

import numpy as np
import sympy as sp
from scipy.integrate import solve_ivp
from scipy.special import gammaln

from . import fit_data as FD
from . import settings as ST
from .metrics import populations
from .units import OBS_SPECIAL, TIME_UNITS, UnitError

NOISE = ("poisson", "negbin", "gaussian")
SCALES = ("identity", "sqrt", "log1p")
ANCHORS = ("start", "end")
SERIES_KEYS = {"name", "noise", "reporting_fraction", "dispersion", "sigma", "scale", "interval", "anchor", "baseline", "population"}
PARAM_FIELDS = {"value", "fit", "min", "max", "start"}
DEFAULT_BOUNDS = {"reporting_fraction": (1e-6, 1.0), "dispersion": (0.0, 100.0), "sigma": (1e-8, 1e12), "origin": (0.0, 1e6)}
TOL_INT = 1e-9


class SpecError(ValueError):
    """The fit specification cannot be used; the message says what to fix."""


# ---------------------------------------------------------------------------------------------------- likelihood terms
def _g(scale, x):
    return x if scale == "identity" else np.sqrt(x) if scale == "sqrt" else np.log1p(x)


def loglik_terms(noise, y, mu, dispersion=None, sigma=None, scale="identity"):
    """Log-likelihood of each observation y given its expected value mu (arrays of equal length; mu is floored at settings.FIT mean_floor)."""
    y = np.asarray(y, dtype=float)
    mu = np.maximum(np.asarray(mu, dtype=float), ST.FIT["mean_floor"])
    if noise == "poisson":
        return y * np.log(mu) - mu - gammaln(y + 1)
    if noise == "negbin":
        phi = float(dispersion)
        if phi < 1e-8:
            return loglik_terms("poisson", y, mu)
        k = 1.0 / phi                                       # size; variance mu + mu^2 / k
        return gammaln(y + k) - gammaln(k) - gammaln(y + 1) + k * np.log(k / (k + mu)) + y * np.log(mu / (k + mu))
    if noise == "gaussian":
        s = float(sigma)
        z, m = _g(scale, y), _g(scale, mu)
        return -0.5 * np.log(2 * math.pi * s * s) - (z - m) ** 2 / (2 * s * s)
    raise SpecError(f"Unknown noise {noise!r}.")


# ---------------------------------------------------------------------------------------------------- the specification
def _param(entry, key, default_start):
    """One observation parameter as (value, fit, lo, hi, start)."""
    lo0, hi0 = DEFAULT_BOUNDS[key]
    if isinstance(entry, bool) or entry is None:
        raise SpecError(f"{key} must be a number or an object such as {{\"value\": 0.3, \"fit\": true}}.")
    if isinstance(entry, (int, float)):
        entry = {"value": entry}
    if not isinstance(entry, dict):
        raise SpecError(f"{key} must be a number or an object, got {entry!r}.")
    extra = sorted(set(entry) - PARAM_FIELDS)
    if extra:
        raise SpecError(f"{key}: unknown field {extra[0]!r}. Allowed: {', '.join(sorted(PARAM_FIELDS))}.")
    fit = bool(entry.get("fit", False))
    lo, hi = float(entry.get("min", lo0)), float(entry.get("max", hi0))
    if not (lo < hi) or not math.isfinite(lo) or not math.isfinite(hi) or lo < 0 or (lo == 0 and key not in ("dispersion", "origin")):
        raise SpecError(f"{key}: the bounds must be finite with {'0 <= min' if key in ('dispersion', 'origin') else '0 < min'} < max, got min {lo:g} and max {hi:g}.")
    if key == "reporting_fraction" and hi > 1:
        raise SpecError(f"reporting_fraction: the upper bound cannot exceed 1, got {hi:g}.")
    val = entry.get("value", entry.get("start", default_start))
    start = float(entry.get("start", val))
    for nm, v in (("value", val), ("start", start)):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(float(v)):
            raise SpecError(f"{key}: {nm} must be a finite number.")
    val = float(val)
    if not lo <= val <= hi or not lo <= start <= hi:
        raise SpecError(f"{key}: the value {val:g} (start {start:g}) is outside the bounds [{lo:g}, {hi:g}].")
    return dict(value=val, fit=fit, min=lo, max=hi, start=start)


def clean_spec(spec, dataset):
    """Validate a fit specification against a dataset and return the cleaned, complete form (every default written out)."""
    if not isinstance(spec, dict) or set(spec) - {"series", "origin"}:
        raise SpecError("The specification must be an object with a 'series' list (and, optionally, an 'origin').")
    entries = spec.get("series")
    if not isinstance(entries, list) or not entries:
        raise SpecError("List at least one series in 'series'.")
    names = [s["name"] for s in dataset.series]
    out, seen = [], set()
    for i, e in enumerate(entries, 1):
        if not isinstance(e, dict):
            raise SpecError(f"Series {i} must be an object.")
        extra = sorted(set(e) - SERIES_KEYS)
        if extra:
            close = difflib.get_close_matches(extra[0], sorted(SERIES_KEYS), n=1)
            raise SpecError(f"Series {i}: unknown field {extra[0]!r}" + (f" (did you mean {close[0]!r}?)" if close else "") + ".")
        nm = e.get("name")
        if nm not in names:
            close = difflib.get_close_matches(str(nm), names, n=1)
            raise SpecError(f"Series {i}: the data has no series {nm!r}." + (f" Did you mean {close[0]!r}?" if close else f" Series: {', '.join(names)}."))
        if nm in seen:
            raise SpecError(f"The series {nm!r} is listed twice.")
        seen.add(nm)
        noise = e.get("noise")
        if noise not in NOISE:
            raise SpecError(f"Series {nm!r}: 'noise' must be one of {', '.join(NOISE)}, got {noise!r}.")
        c = dict(name=nm, noise=noise, reporting_fraction=_param(e.get("reporting_fraction", 1.0), "reporting_fraction", 1.0))
        if noise == "negbin":
            if "dispersion" not in e:
                raise SpecError(f"Series {nm!r}: negative binomial noise needs 'dispersion' (phi: variance = mean + phi mean^2; 0 is Poisson).")
            c["dispersion"] = _param(e["dispersion"], "dispersion", 0.1)
        elif "dispersion" in e:
            raise SpecError(f"Series {nm!r}: 'dispersion' only goes with negative binomial noise.")
        if noise == "gaussian":
            if "sigma" not in e:
                raise SpecError(f"Series {nm!r}: Gaussian noise needs 'sigma', the standard deviation on the chosen scale.")
            c["sigma"] = _param(e["sigma"], "sigma", 1.0)
            c["scale"] = e.get("scale", "identity")
            if c["scale"] not in SCALES:
                raise SpecError(f"Series {nm!r}: 'scale' must be one of {', '.join(SCALES)}.")
        elif "sigma" in e or "scale" in e:
            raise SpecError(f"Series {nm!r}: 'sigma' and 'scale' only go with Gaussian noise.")
        q = next(s["quantity"] for s in dataset.series if s["name"] == nm)
        if q == "new_infections":
            anchor = e.get("anchor")
            if anchor is None:
                raise SpecError(f"Series {nm!r} counts new infections over a reporting period, so say what a row's date means: 'anchor' \"start\" "
                                "(the date is the first day of the period, for example a week beginning on that Monday) or \"end\" (the date is the "
                                "last day, for example a week ending on that Sunday or the day a report was issued). A shift of one period gives "
                                "a fit that looks fine and is wrong, so there is no default.")
            if anchor not in ANCHORS:
                raise SpecError(f"Series {nm!r}: 'anchor' must be 'start' or 'end'.")
            c["anchor"] = anchor
            iv = e.get("interval")
            if iv is not None:
                if not isinstance(iv, dict) or set(iv) != {"value", "unit"} or iv["unit"] not in TIME_UNITS \
                        or not isinstance(iv["value"], (int, float)) or isinstance(iv["value"], bool) or not iv["value"] > 0:
                    raise SpecError(f"Series {nm!r}: 'interval' must look like {{\"value\": 1, \"unit\": \"week\"}} with a positive value.")
                c["interval"] = dict(value=float(iv["value"]), unit=iv["unit"])
        elif any(k in e for k in ("interval", "anchor")):
            raise SpecError(f"Series {nm!r}: 'interval' and 'anchor' only go with new_infections (a count over a reporting period).")
        if q in OBS_SPECIAL and "population" in e:
            c["population"] = e["population"]
        elif "population" in e:
            raise SpecError(f"Series {nm!r} measures a compartment; 'population' only goes with new infections.")
        if q == "cumulative_new_infections":
            b = e.get("baseline", 0.0)
            if not isinstance(b, (int, float)) or isinstance(b, bool) or not math.isfinite(b) or b < 0:
                raise SpecError(f"Series {nm!r}: 'baseline' (cases before the first date) must be a number of at least 0.")
            c["baseline"] = float(b)
        elif "baseline" in e:
            raise SpecError(f"Series {nm!r}: 'baseline' only goes with a cumulative series.")
        out.append(c)
    cleaned = dict(series=out)
    if "origin" in spec:
        o = spec["origin"]
        if isinstance(o, dict) and o.get("fit") and "max" not in o:
            raise SpecError("origin: a fitted origin needs 'max', the longest time the epidemic may have run before the first row (in the model's time unit).")
        cleaned["origin"] = _param(o, "origin", 0.0)
    return cleaned


def spec_sha256(cleaned):
    """SHA-256 of a cleaned specification (what was assumed about the observations)."""
    body = json.dumps(cleaned, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


# ---------------------------------------------------------------------------------------------------- the likelihood
class Likelihood:
    """The log-likelihood of a dataset under a model and a fit specification. Build once, then call with parameter values:
    `ll = Likelihood(model, dataset, spec); ll({"beta": 0.4, "cases:reporting_fraction": 0.3})`.
    Keys of the argument are model parameter names and observation parameters named '<series>:reporting_fraction', '<series>:dispersion'
    and '<series>:sigma', 'origin' (the time from model time zero to the first data row, when the specification has an origin), and
    'init:<compartment>' for an initial value; anything not given keeps the model's value or the specification's value.
    Returns -inf when the model cannot be simulated at those values."""

    def __init__(self, model, dataset, spec):
        self.model, self.data = model, dataset
        self.notes = list(dataset.validate_for_model(model))
        self.spec = clean_spec(spec, dataset)
        if "origin" in self.spec and "origin" in model.parameters:
            raise SpecError("The model has a parameter called 'origin', which is also the name of the time origin of the fit. Rename the parameter.")
        self.spec_sha256 = spec_sha256(self.spec)
        t, tn = dataset.elapsed(model)
        self.t, self.notes = np.asarray(t, dtype=float), self.notes + list(tn)
        self._pops = populations(model)
        self._series = [self._prepare(c) for c in self.spec["series"]]
        xs = [model.x[c] for c in model.compartments]
        ps = list(model.p.values())
        self._f = sp.lambdify(xs + ps, [model.rhs[c] for c in model.compartments], "numpy")
        inf = [(f, e) for f, e in zip(model.flows, model.fluxes) if f.infection]
        self._groups = []
        for s in self._series:
            if s["group_key"] is not None and s["group_key"] not in self._groups:
                self._groups.append(s["group_key"])
        self._fl = [sp.lambdify(xs + ps, sum([e for f, e in inf if g is None or f.dst in g] or [0]), "numpy")
                    for g in (None if k == "all" else k for k in self._groups)]
        self.grid, _ = self._layout(self._origin(None))
        self.n_observations = int(sum(s["active"].sum() for s in self._series))

    # ---- set-up
    def _origin_floor(self):
        """The smallest origin the fit allows (the fixed value when it is not fitted); rows are left out by this, so the data used do not
        change while the origin moves."""
        o = self.spec.get("origin")
        return 0.0 if o is None else (o["min"] if o["fit"] else o["value"])

    def _origin(self, theta):
        """Time, in the model's unit, from model time zero to the first data row (0 unless the specification sets an origin)."""
        o = self.spec.get("origin")
        if o is None:
            return 0.0
        return float((theta or {}).get("origin", o["value"]))

    def _layout(self, origin):
        """The simulation grid for an origin and, for each series, the grid indices of its model times. A row's model time is its time since the
        first row plus the origin; a period that would begin before model time zero is cut at zero."""
        pieces = [np.array([0.0])]
        for s in self._series:
            if s["times"] is not None:
                s["mt"] = np.concatenate([np.maximum(s["lo"] + origin, 0.0), s["hi"] + origin]) if s["q"] == "new_infections" else s["times"] + origin
                pieces.append(s["mt"])
        grid = np.unique(np.round(np.concatenate(pieces), 12))
        for s in self._series:
            if s["times"] is not None:
                s["idx"] = np.searchsorted(grid, np.round(s["mt"], 12))
        return grid, None

    def _prepare(self, c):
        m, ds = self.model, self.data
        ser = next(s for s in ds.series if s["name"] == c["name"])
        y = np.array([np.nan if v is None else v for v in ser["values"]], dtype=float)
        q = ser["quantity"]
        active = ~np.isnan(y)
        if c["noise"] in ("poisson", "negbin") and np.any(np.abs(y[active] - np.round(y[active])) > TOL_INT):
            raise SpecError(f"Series {c['name']!r} has values that are not whole numbers, so {c['noise']} noise cannot be used. "
                            "Use Gaussian noise, or check the column.")
        s = dict(spec=c, y=y, q=q, active=active, group_key=None, times=None, idx=None, lower=None)
        if q == "new_infections":
            s["group_key"] = self._group(c, q)
            period = self._period(c)
            lo = self.t - period if c["anchor"] == "end" else self.t.copy()
            hi = self.t.copy() if c["anchor"] == "end" else self.t + period
            early = lo + self._origin_floor() < -1e-12
            if (early & active).any():
                self.notes.append(f"{c['name']}: {int((early & active).sum())} row(s) whose reporting period starts before model time zero are left out.")
            s["active"] = active & ~early
            s["lo"], s["hi"] = lo, hi
            s["times"] = np.concatenate([lo, hi])
            s["period"] = period
        elif q == "cumulative_new_infections":
            s["group_key"] = self._group(c, q)
            s["times"] = self.t.copy()
            if active.any() and np.nanmin(y[active]) > 0 and c.get("baseline", 0.0) == 0:
                self.notes.append(f"{c['name']}: the first cumulative count is above zero but the baseline is 0; the model counts from time zero. "
                                  "Set 'baseline' to the count before the first date.")
        else:
            s["times"] = self.t.copy()
        s["n"] = len(y)
        return s

    def _group(self, c, q):
        m = self.model
        pop = c.get("population")
        if pop is not None and pop not in m.compartments:
            raise SpecError(f"Series {c['name']!r}: 'population' must be a compartment of the model, got {pop!r}.")
        if len(self._pops) > 1:
            if pop is None:
                raise SpecError(f"Series {c['name']!r}: the model has {len(self._pops)} populations ({'; '.join(', '.join(g) for g in self._pops)}). "
                                "Name one compartment of the population whose new infections were counted in 'population'.")
            g = next((g for g in self._pops if pop in g), None)
            if g is None:
                raise SpecError(f"Series {c['name']!r}: {pop!r} is not in a population of individuals.")
            return tuple(g)
        if pop is not None and self._pops and pop not in self._pops[0]:
            raise SpecError(f"Series {c['name']!r}: {pop!r} is not in the population of individuals.")
        return tuple(self._pops[0]) if self._pops else "all"

    def _period(self, c):
        tu = self.model.time_unit
        iv = c.get("interval")
        if iv is not None:
            return iv["value"] * TIME_UNITS[iv["unit"]] / TIME_UNITS[tu]
        gaps = np.diff(self.t)
        med = float(np.median(gaps))
        if np.any(np.abs(gaps - med) > ST.FIT["regular_spacing_tol"] * med):
            raise SpecError(f"Series {c['name']!r}: the observations are not evenly spaced, so the reporting period cannot be read from the "
                            "data. Give 'interval' (for example {\"value\": 1, \"unit\": \"week\"}).")
        return med

    def _stock(self, states, q):
        """The simulated size of a compartment, or of a sum of compartments (`I+R+D`), at every grid time."""
        parts = FD.stock_parts(q, self.model.compartments)
        return sum(states[self.model.compartments.index(p)] for p in parts)

    def reading(self):
        """How each series was read, in plain words, for the researcher to confirm before fitting (the interface shows these sentences).
        Returns a list of dicts: name, text, and for new-infection series the reporting period and the anchor."""
        out, tu = [], self.model.time_unit
        first, last = self.data.time[0], self.data.time[-1]
        for s in self._series:
            c, q = s["spec"], s["q"]
            if q == "new_infections":
                per = s["period"]
                days = per * TIME_UNITS[tu] if tu in TIME_UNITS else None
                span = (f"{days:g} days" if days is not None else f"{per:g} {tu}")
                how = "starting on" if c["anchor"] == "start" else "ending on"
                text = (f"{c['name']}: row {first} = new infections in the {span} {how} that date (the last row, {last}, the {span} {how} {last}). "
                        "Each count is compared with the model's new infections over that period.")
                if c["anchor"] == "end":
                    text += " Rows whose period would start before the first date are left out."
                out.append(dict(name=c["name"], text=text, anchor=c["anchor"], period=per, time_unit=tu))
            elif q == "cumulative_new_infections":
                out.append(dict(name=c["name"], text=f"{c['name']}: row {first} = total new infections from the start up to that date, plus a baseline of "
                                f"{c.get('baseline', 0.0):g}.", anchor=None, period=None, time_unit=tu))
            else:
                parts = FD.stock_parts(q, self.model.compartments)
                what = f"the number in compartment {q}" if len(parts) == 1 else f"the sum of the compartments {', '.join(parts[:-1])} and {parts[-1]}"
                out.append(dict(name=c["name"], text=f"{c['name']}: row {first} = {what} on that date (a snapshot, not a count over a period).",
                                anchor=None, period=None, time_unit=tu))
        o = self.spec.get("origin")
        if o:
            if o["fit"]:
                out.append(dict(name="(origin)", text=f"The epidemic may have started up to {o['max']:g} {tu} before the first row ({first}); how long before is fitted "
                                "(model time zero is that moment, and the model's starting values hold then).", anchor=None, period=None, time_unit=tu))
            elif o["value"]:
                out.append(dict(name="(origin)", text=f"Model time zero is {o['value']:g} {tu} before the first row ({first}); the model's starting values hold then.",
                                anchor=None, period=None, time_unit=tu))
        r = getattr(self.data, "reading", None)
        if r:
            bits = [f"{f['column']} = {f['value']}" for f in r.get("filters", [])]
            if bits:
                out.append(dict(name="(file)", text=f"Only rows with {' and '.join(bits)} were used: {r['rows_used']} of {r['rows_in_file']} rows "
                                f"({r['rows_left_out_by_filter']} left out by the filter).", anchor=None, period=None, time_unit=tu))
            if "sum_over" in r:
                out.append(dict(name="(file)", text=f"Counts were added up over {len(r['sum_over']['groups'])} groups of {r['sum_over']['column']} "
                                f"({', '.join(r['sum_over']['groups'])}).", anchor=None, period=None, time_unit=tu))
        for n in self.data.notes:
            if "missing" in n:
                out.append(dict(name="(file)", text=n + " Missing values are skipped; they are never treated as zero.", anchor=None, period=None, time_unit=tu))
        return out

    # ---- simulation and prediction
    def simulate(self, theta=None, grid=None):
        """States and running new-infection counts on the time grid (the data grid unless `grid` is given). Returns (states, counts) with shapes
        (n_comp, n_t) and (n_groups, n_t), or None when the integration fails."""
        theta = theta or {}
        if grid is None:
            grid, _ = self._layout(self._origin(theta))
        m = self.model
        known = list(m.parameters) + self.obs_keys() + self.init_keys()
        unknown = [k for k in theta if k not in known]
        if unknown:
            close = difflib.get_close_matches(unknown[0], known, n=1)
            raise SpecError(f"Unknown parameter {unknown[0]!r}." + (f" Did you mean {close[0]!r}?" if close else ""))
        pv = [float(theta.get(k, m.parameters[k])) for k in m.p]
        n, ng = len(m.compartments), len(self._fl)

        def rhs(t, y):
            d = np.array(self._f(*y[:n], *pv), dtype=float)
            return np.concatenate([d, [float(fl(*y[:n], *pv)) for fl in self._fl]]) if ng else d
        y0 = [float(theta.get(f"init:{c}", m.init[c])) for c in m.compartments] + [0.0] * ng
        try:
            s = solve_ivp(rhs, (0.0, float(grid[-1])), y0, method=ST.FIT["method"], t_eval=grid, rtol=ST.FIT["rtol"], atol=ST.FIT["atol"])
        except (ValueError, FloatingPointError, OverflowError):
            return None
        if not s.success or not np.all(np.isfinite(s.y)):
            return None
        return s.y[:n], s.y[n:]

    def init_keys(self):
        return [f"init:{c}" for c in self.model.compartments]

    def obs_keys(self):
        keys = ["origin"] if "origin" in self.spec else []
        for c in self.spec["series"]:
            keys += [f"{c['name']}:{k}" for k in ("reporting_fraction", "dispersion", "sigma") if k in c]
        return keys

    def obs_value(self, c, key, theta):
        return float(theta.get(f"{c['name']}:{key}", c[key]["value"]))

    def predict(self, theta=None):
        """Expected observed values for every series (reporting fraction applied), as {name: array with NaN where no prediction applies},
        or None when the model cannot be simulated."""
        theta = theta or {}
        sim = self.simulate(theta)
        if sim is None:
            return None
        states, counts = sim
        out = {}
        for s in self._series:
            c = s["spec"]
            rho = self.obs_value(c, "reporting_fraction", theta)
            if s["q"] == "new_infections":
                gi = self._groups.index(s["group_key"])
                n = s["n"]
                mean = counts[gi][s["idx"][n:]] - counts[gi][s["idx"][:n]]
            elif s["q"] == "cumulative_new_infections":
                gi = self._groups.index(s["group_key"])
                out[c["name"]] = c.get("baseline", 0.0) + rho * np.maximum(counts[gi][s["idx"]], 0.0)
                continue
            else:
                mean = self._stock(states, s["q"])[s["idx"]]
            out[c["name"]] = rho * np.maximum(mean, 0.0)
        return out

    def curve(self, theta=None, n=120, extend=0.0):
        """The expected observed values as a smooth curve, for plotting and bands: for `n` times from the first to the last row (plus `extend`
        times the span beyond the last row) the value a data row at that time would have: the model count over the reporting period for new
        infections (a period starting or ending at that time, as the series is anchored), the running total for a cumulative series, the state
        for a compartment. Returns dict(times=<model time>, series={name: array}) or None when the model cannot be simulated."""
        theta = theta or {}
        t0, t1 = float(self.t[0]), float(self.t[-1])
        times = np.linspace(t0, t1 + extend * (t1 - t0), int(n))
        o = self._origin(theta)
        need = [np.array([0.0]), times + o]
        for s in self._series:
            if s["q"] == "new_infections":
                per = s["period"]
                need += [np.maximum((times - per if s["spec"]["anchor"] == "end" else times) + o, 0.0),
                         (times if s["spec"]["anchor"] == "end" else times + per) + o]
        grid = np.unique(np.round(np.concatenate(need), 12))
        grid = grid[grid >= 0]
        sim = self.simulate(theta, grid)
        if sim is None:
            return None
        states, counts = sim
        at = lambda tt: np.searchsorted(grid, np.round(tt, 12))
        out = {}
        for s in self._series:
            c = s["spec"]
            rho = self.obs_value(c, "reporting_fraction", theta)
            if s["q"] == "new_infections":
                gi = self._groups.index(s["group_key"])
                lo, hi = (times - s["period"], times) if c["anchor"] == "end" else (times, times + s["period"])
                lo = np.maximum(lo + o, 0.0)
                out[c["name"]] = rho * np.maximum(counts[gi][at(hi + o)] - counts[gi][at(lo)], 0.0)
            elif s["q"] == "cumulative_new_infections":
                gi = self._groups.index(s["group_key"])
                out[c["name"]] = c.get("baseline", 0.0) + rho * np.maximum(counts[gi][at(times + o)], 0.0)
            else:
                out[c["name"]] = rho * np.maximum(self._stock(states, s["q"])[at(times + o)], 0.0)
        return dict(times=times, series=out)

    def terms(self, theta=None):
        """Log-likelihood terms per series: {name: array, NaN where the row is missing or left out}; None when the model cannot be simulated."""
        theta = theta or {}
        pred = self.predict(theta)
        if pred is None:
            return None
        out = {}
        for s in self._series:
            c = s["spec"]
            t = np.full(s["n"], np.nan)
            a = s["active"]
            t[a] = loglik_terms(c["noise"], s["y"][a], pred[c["name"]][a],
                                dispersion=self.obs_value(c, "dispersion", theta) if "dispersion" in c else None,
                                sigma=self.obs_value(c, "sigma", theta) if "sigma" in c else None, scale=c.get("scale", "identity"))
            out[c["name"]] = t
        return out

    def __call__(self, theta=None):
        t = self.terms(theta)
        if t is None:
            return -math.inf
        total = float(sum(np.nansum(v) for v in t.values()))
        return total if math.isfinite(total) else -math.inf
