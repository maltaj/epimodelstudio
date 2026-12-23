"""AIC and AICc, and the comparison of fits (fitting, step 6).

AIC = -2 log L + 2k and AICc = AIC + 2k(k + 1)/(n - k - 1), with k the number of fitted quantities (model parameters, fitted initial values and
fitted observation parameters) and n the number of observations used. AICc is undefined when n - k - 1 <= 0.

Two fits may be compared only when their likelihoods describe the same data in the same way: the same data record (checksum), the same
series (name, quantity, anchor and reporting period), the same number of rows used, and the same kind of likelihood for each series (counts
by Poisson or negative binomial are probabilities and may be compared with one another; a Gaussian is a density on a stated scale and is
comparable only with a Gaussian on the same scale). Anything else is refused with the first difference named. The comparison says which
model the data support better for these data; it does not say that either is right, and the Akaike weights are relative to the models in the
set and nothing else.
"""
import math

import numpy as np

from .fit_opt import FitError

KIND = {"poisson": "count", "negbin": "count", "gaussian": "gaussian"}


def information(fit):
    """k, n, log-likelihood, AIC and AICc of one FitResult (AICc is None when n - k - 1 <= 0)."""
    if fit.best is None:
        raise FitError("There is no fitted optimum for this fit.")
    k, n, ll = len(fit.frees), int(fit.likelihood.n_observations), float(fit.loglik)
    aic = -2.0 * ll + 2.0 * k
    aicc = aic + 2.0 * k * (k + 1) / (n - k - 1) if n - k - 1 > 0 else None
    return dict(k=k, n=n, loglik=ll, aic=aic, aicc=aicc)


def _shape(fit):
    ll = fit.likelihood
    rows = []
    for s in ll._series:
        c = s["spec"]
        kind = KIND[c["noise"]] + (f" on the {c.get('scale', 'identity')} scale" if c["noise"] == "gaussian" else "")
        rows.append((c["name"], s["q"], c.get("anchor"), round(float(s["period"]), 9) if s.get("period") is not None else None, kind))
    return ll.data.data_sha256, int(ll.n_observations), rows


def comparable(fits):
    """Raise FitError naming the first reason the fits cannot be compared; return None when they can."""
    names = list(fits)
    ref = _shape(fits[names[0]])
    for nm in names[1:]:
        cur = _shape(fits[nm])
        if cur[0] != ref[0]:
            raise FitError(f"'{nm}' and '{names[0]}' were fitted to different data (the data checksums differ), so their likelihoods cannot be compared.")
        if cur[1] != ref[1]:
            raise FitError(f"'{nm}' used {cur[1]} observations and '{names[0]}' used {ref[1]}; likelihoods are comparable only on the same rows "
                           "(check the anchor and the rows left out).")
        if len(cur[2]) != len(ref[2]):
            raise FitError(f"'{nm}' fits {len(cur[2])} series and '{names[0]}' fits {len(ref[2])}.")
        for a, b in zip(cur[2], ref[2]):
            if a != b:
                what = "the kind of likelihood" if a[:4] == b[:4] else "the series definition"
                raise FitError(f"'{nm}' and '{names[0]}' differ in {what} for series {a[0]!r}: {a[1:]} against {b[1:]}. "
                               "AIC is comparable only for the same series read the same way and the same kind of likelihood.")
    return None


def compare(fits):
    """Compare named FitResults. Returns a dict: a row per model (k, n, loglik, AIC, AICc, delta, weight) sorted best first, the criterion
    used (AICc when it is defined for every model, otherwise AIC), and notes. `fits` is a dict name -> FitResult (at least two)."""
    if not isinstance(fits, dict) or len(fits) < 2:
        raise FitError("Give at least two fits as a dict of name -> fit.")
    comparable(fits)
    info = {nm: information(f) for nm, f in fits.items()}
    use = "AICc" if all(v["aicc"] is not None for v in info.values()) else "AIC"
    key = "aicc" if use == "AICc" else "aic"
    best = min(v[key] for v in info.values())
    raw = {nm: math.exp(-0.5 * (v[key] - best)) for nm, v in info.items()}
    tot = sum(raw.values())
    rows = [dict(name=nm, k=v["k"], n=v["n"], loglik=v["loglik"], aic=v["aic"], aicc=v["aicc"], delta=v[key] - best, weight=raw[nm] / tot)
            for nm, v in info.items()]
    rows.sort(key=lambda r: r["delta"])
    notes = []
    if use == "AIC":
        notes.append("AICc is undefined for at least one model (too few observations for its number of fitted quantities), so AIC is used; "
                     "with this few observations AIC favours the more complex model.")
    for nm, f in fits.items():
        if f.status != "complete":
            notes.append(f"'{nm}': the fit was {f.status}; its likelihood may not be the maximum.")
        if any(c["status"] != "pass" for c in f.checks):
            notes.append(f"'{nm}': a check of the fit failed; look at it before relying on the comparison.")
        if f.at_bound:
            notes.append(f"'{nm}': {', '.join(b['key'] for b in f.at_bound)} sits on a bound, which can mean the model needs a wider range.")
    notes.append("A difference in AICc of less than about 2 between two models is usually not worth a choice; the weights are relative to this set of models only.")
    return dict(criterion=use, rows=rows, notes=notes,
                statement="This ranks the models by how well they describe these data for the number of quantities they fit. It does not show that "
                          "the best of them is right, or that the data could not also be described by a model that was not tried.")
