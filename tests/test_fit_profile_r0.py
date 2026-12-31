"""Profile-likelihood interval for R0 as a derived quantity (fitting, added after step 9)."""
import math

import numpy as np
import pytest
from scipy.optimize import minimize_scalar

from epimodelstudio import fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_region as RG
import test_fit_profile as T


@pytest.fixture(scope="module")
def fit2():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    st = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0), "gamma": dict(min=0.05, max=1.0, start=0.3)}, n_starts=4, seed=1)
    return OPT.fit(ll, st)


def test_the_profile_matches_a_brute_force_search_over_the_other_quantity(fit2):
    r = PR.profile_r0(fit2)
    fn = RG.r0_function(fit2.likelihood.model)
    assert r["available"] and r["complete"] and r["pivot"] in ("beta", "gamma")
    assert r["estimate"] == pytest.approx(fn(fit2.theta), rel=1e-9)
    # R0 = beta * S0 / (gamma * N) here: hold it at r and maximise over gamma by hand
    s0n = fn({"beta": 1.0, "gamma": 1.0})

    def brute(rv):
        def neg(g):
            return -fit2.likelihood({"beta": rv * g / s0n, "gamma": g})
        lo, hi = max(0.05, 0.05 * s0n / rv), min(1.0, 3.0 * s0n / rv)                      # keep beta inside its bounds
        return -minimize_scalar(neg, bounds=(lo, hi), method="bounded", options=dict(xatol=1e-9)).fun
    for end in ("lower", "upper"):
        assert brute(r[end]) == pytest.approx(fit2.loglik - r["drop"], abs=2e-2)
    assert r["lower"] < r["estimate"] < r["upper"] and not r["lower_open"] and not r["upper_open"]


def test_the_r0_interval_is_narrower_than_the_sampled_range_is_wide_and_contains_the_truth(fit2):
    r = PR.profile_r0(fit2)
    true_r0 = RG.r0_function(fit2.likelihood.model)({"beta": 0.4, "gamma": 0.2})
    assert r["lower"] < true_r0 < r["upper"]
    assert r["lower_profile"] == pytest.approx(fit2.loglik - r["drop"], abs=5e-3) and r["upper_profile"] == pytest.approx(fit2.loglik - r["drop"], abs=5e-3)
    xs = [p[0] for p in r["curve"]]
    assert xs == sorted(xs) and max(p[1] for p in r["curve"]) == pytest.approx(fit2.loglik, abs=1e-6)
    assert PR.profile_r0(fit2)["lower"] == r["lower"]                                       # deterministic
    assert "R0 as a derived quantity" in r["method"]


def test_a_single_fitted_parameter_profiles_r0_through_it():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=3, seed=1))
    r = PR.profile_r0(fit)
    b = PR.profile(fit).intervals[0]
    k = RG.r0_function(ll.model)({"beta": 1.0})
    assert r["pivot"] == "beta" and r["lower"] == pytest.approx(b["lower"] * k, rel=2e-3) and r["upper"] == pytest.approx(b["upper"] * k, rel=2e-3)


def test_a_side_the_bounds_cannot_reach_is_reported_open_with_the_pivot_named():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, dict(parameters={"beta": dict(min=0.38, max=0.43, start=0.4), "gamma": dict(min=0.19, max=0.215, start=0.2)}, n_starts=3, seed=1))
    r = PR.profile_r0(fit)
    assert r["available"] and (r["lower_open"] or r["upper_open"])
    assert any("not determined" in n and r["pivot"] in n for n in r["notes"])
    assert r["lower"] <= r["estimate"] <= r["upper"]


def test_no_pivot_means_not_available_with_a_reason():
    spec = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=dict(fit=True, min=0.05, max=1.0, start=0.4))])
    ll = FO.Likelihood(T.sir_model(), T.DATA, spec)
    fit = OPT.fit(ll, dict(n_starts=2, seed=1))
    r = PR.profile_r0(fit)
    assert r["available"] is False and "moves R0" in r["reason"]


def test_a_stopped_run_says_so_and_a_cancel_is_honoured(fit2):
    r = PR.profile_r0(fit2, cancel=lambda: True)
    assert r["available"] and r["complete"] is False and r["stopped"] == "cancelled" and "lower" not in r
