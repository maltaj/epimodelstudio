"""Profile-likelihood intervals (fitting, step 5): analytic cases, open sides, a better optimum, budgets, and a real fit."""
import json
import math
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.stats import norm

from epimodelstudio import fit_data as FD, fit_obs as FO, fit_opt as OPT, fit_profile as PR
from epimodelstudio.model import Model

Z95 = float(norm.ppf(0.975))


# ---------------------------------------------------------------------------------------------- stand-in fits with known answers
def stand_in(f, frees, theta, ll):
    u = [fr.to_u(theta[fr.key]) for fr in frees]
    return SimpleNamespace(best=dict(u_end=u), frees=frees, likelihood=f, theta=dict(theta), loglik=ll, settings_sha256="0" * 64)


SIGMA = np.array([[1.0, 0.9], [0.9, 1.5]])
PREC = np.linalg.inv(SIGMA)
MU = np.array([1.0, 2.0])


def bivariate(t):
    d = np.array([t["a"] - MU[0], t["b"] - MU[1]])
    return float(-0.5 * d @ PREC @ d)


def bivariate_fit():
    frees = [OPT.Free("a", "parameter", -10, 10, 0.0, "linear"), OPT.Free("b", "parameter", -10, 10, 0.0, "linear")]
    return stand_in(bivariate, frees, dict(a=1.0, b=2.0), 0.0)


def test_interval_matches_the_analytic_answer_for_a_correlated_normal():
    r = PR.profile(bivariate_fit())
    a, b = r.intervals
    assert a["lower"] == pytest.approx(1 - Z95 * math.sqrt(SIGMA[0, 0]), abs=1e-3) and a["upper"] == pytest.approx(1 + Z95 * math.sqrt(SIGMA[0, 0]), abs=1e-3)
    assert b["lower"] == pytest.approx(2 - Z95 * math.sqrt(SIGMA[1, 1]), abs=1e-3) and b["upper"] == pytest.approx(2 + Z95 * math.sqrt(SIGMA[1, 1]), abs=1e-3)
    assert a["lower_status"] == a["upper_status"] == "found" and not a["lower_open"]
    assert [c["status"] for c in r.checks] == ["pass"] * 3 and r.status == "complete"


def test_the_other_quantities_are_re_optimised_not_held_fixed():
    r = PR.profile(bivariate_fit(), keys=["a"])
    held_fixed = Z95 / math.sqrt(PREC[0, 0])                                       # what an interval with b held at its estimate would give
    assert held_fixed < 0.7 * Z95 * math.sqrt(SIGMA[0, 0])
    assert r.intervals[0]["upper"] - 1 > 1.4 * held_fixed


@pytest.mark.parametrize("level", [0.90, 0.99])
def test_other_levels_use_the_chi_square_quantile(level):
    r = PR.profile(bivariate_fit(), keys=["a"], level=level)
    assert r.intervals[0]["upper"] == pytest.approx(1 + float(norm.ppf((1 + level) / 2)), abs=2e-3)
    assert r.drop == pytest.approx(float(norm.ppf((1 + level) / 2)) ** 2 / 2, rel=1e-9)


def test_a_flat_profile_is_reported_as_not_determined_not_as_a_number():
    flat = lambda t: -0.5 * ((t["a"] - 1.0) / 0.5) ** 2 - 0.5 * ((t["b"] - 2.0) / 80.0) ** 2
    frees = [OPT.Free("a", "parameter", -10, 10, 0.0, "linear"), OPT.Free("b", "parameter", -10, 10, 0.0, "linear")]
    r = PR.profile(stand_in(flat, frees, dict(a=1.0, b=2.0), 0.0))
    a, b = r.intervals
    assert not a["lower_open"] and not a["upper_open"]
    assert b["lower_open"] and b["upper_open"] and (b["lower"], b["upper"]) == (-10, 10)
    assert any("not determined" in n for n in b["notes"])


def test_an_estimate_on_a_bound_gives_that_side_without_a_search():
    f = lambda t: -0.5 * (t["a"] - 3.0) ** 2
    frees = [OPT.Free("a", "parameter", -10, 2.0, 0.0, "linear")]
    r = PR.profile(stand_in(f, frees, dict(a=2.0), f(dict(a=2.0))))
    a = r.intervals[0]
    assert a["upper"] == 2.0 and a["upper_status"] == "bound" and "sits on this bound" in a["notes"][0]
    assert a["lower_status"] == "found" and a["lower"] == pytest.approx(3.0 - math.sqrt(1.0 + 2 * PR.drop_for(0.95)), abs=2e-3)


def test_a_better_point_found_while_profiling_is_reported():
    def two_hills(t):
        return max(-0.5 * (t["a"] + 4) ** 2, 3.0 - 0.5 * (t["a"] + 1.5) ** 2)
    frees = [OPT.Free("a", "parameter", -10, 10, 0.0, "linear")]
    r = PR.profile(stand_in(two_hills, frees, dict(a=-4.0), 0.0))
    assert r.better is not None and r.better["loglik"] > 2.0 and r.better["at_value"] == pytest.approx(-1.0, abs=0.1)     # a point at least this good, not the peak
    assert r.checks[0]["status"] == "FAIL" and "run the fit again" in r.checks[0]["detail"]


def test_log_scale_quantity_is_walked_on_its_own_scale():
    f = lambda t: -0.5 * ((math.log(t["k"]) - math.log(2.0)) / 0.3) ** 2
    frees = [OPT.Free("k", "parameter", 0.001, 1000.0, 1.0, "log")]
    r = PR.profile(stand_in(f, frees, dict(k=2.0), 0.0))
    k = r.intervals[0]
    assert k["lower"] == pytest.approx(2.0 * math.exp(-Z95 * 0.3), rel=2e-3) and k["upper"] == pytest.approx(2.0 * math.exp(Z95 * 0.3), rel=2e-3)


def test_time_budget_and_cancel_return_the_finished_quantities():
    r = PR.profile(bivariate_fit(), time_budget_s=1e-9)
    assert r.status == "stopped: time budget" and r.intervals == []
    done = []
    r = PR.profile(bivariate_fit(), progress=lambda d, n, k, el: done.append(k), cancel=lambda: bool(done))
    assert r.status == "stopped: cancelled" and len(r.intervals) == 1 and r.intervals[0]["key"] == "a"


def test_progress_and_refusals_and_json():
    seen = []
    r = PR.profile(bivariate_fit(), progress=lambda d, n, k, el: seen.append((d, n, k)))
    assert seen == [(1, 2, "a"), (2, 2, "b")]
    json.dumps(r.to_dict())
    with pytest.raises(OPT.FitError, match="Did you mean 'a'"):
        PR.profile(bivariate_fit(), keys=["aa"])
    for bad in (0.2, 1.0, "0.95", True):
        with pytest.raises(OPT.FitError, match="'level'"):
            PR.profile(bivariate_fit(), level=bad)
    with pytest.raises(OPT.FitError, match="no fitted optimum"):
        PR.profile(SimpleNamespace(best=None))


# ---------------------------------------------------------------------------------------------- a real fit
DATES = [f"2020-{m:02d}-{d:02d}" for m, d in [(3, 2), (3, 9), (3, 16), (3, 23), (3, 30), (4, 6), (4, 13), (4, 20), (4, 27), (5, 4), (5, 11), (5, 18)]]


def sir_model(I0=10.0):
    m = Model("SIR counts", ["S", "I", "R"], {"beta": 0.4, "gamma": 0.2},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=100000.0 - I0, I=I0, R=0.0), t_end=200.0)
    m.declare(time_unit="day", pop_unit="people", param_info={"beta": dict(unit="1/day"), "gamma": dict(unit="1/day")})
    return m


def dataset(values):
    rows = "\n".join(f"{d},{v}" for d, v in zip(DATES, values))
    return FD.load_csv(f"date,cases\n{rows}\n", {"time": "date", "series": [{"column": "cases", "quantity": "new_infections"}]})


def synth(spec, seed=3, phi=0.02, n=12):
    ll = FO.Likelihood(sir_model(), dataset([1] * len(DATES)), spec)
    mu = ll.predict({})["cases"]
    k = 1 / phi
    y = np.random.default_rng(seed).negative_binomial(k, k / (k + mu))
    return dataset([int(v) for v in y][:n])


SPEC = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=0.4)])
DATA = synth(SPEC)


def test_real_fit_interval_contains_the_truth_and_every_check_passes():
    fit = OPT.fit(FO.Likelihood(sir_model(), DATA, SPEC), dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=3, seed=1))
    r = PR.profile(fit)
    b = r.intervals[0]
    assert b["lower"] < 0.4 < b["upper"] and b["lower"] < fit.theta["beta"] < b["upper"] and not b["lower_open"] and not b["upper_open"]
    assert b["upper"] - b["lower"] < 0.1
    assert [c["status"] for c in r.checks] == ["pass"] * 3
    assert b["lower_profile"] == pytest.approx(fit.loglik - r.drop, abs=5e-3) and b["upper_profile"] == pytest.approx(fit.loglik - r.drop, abs=5e-3)
    xs = [p[0] for p in b["curve"]]
    assert xs == sorted(xs) and any(p[1] >= fit.loglik - 1e-9 for p in b["curve"])
    r2 = PR.profile(fit)
    assert r2.intervals[0]["lower"] == b["lower"] and r2.intervals[0]["upper"] == b["upper"]          # deterministic


def test_early_data_with_a_fitted_initial_value_and_reporting_fraction_is_not_identified():
    spec = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02,
                             reporting_fraction=dict(fit=True, min=0.05, max=1.0, start=0.4))])
    data = synth(SPEC, n=5)
    fit = OPT.fit(FO.Likelihood(sir_model(), data, spec),
                  dict(initial={"I": dict(min=1, max=1000, start=10)}, n_starts=4, seed=2))
    r = PR.profile(fit)
    open_sides = [(i["key"], s) for i in r.intervals for s in ("lower", "upper") if i[f"{s}_open"]]
    assert open_sides, "the reporting fraction and the initial infected are confounded on early data: at least one side must be open"
    assert any("not determined" in n for i in r.intervals for n in i["notes"])
    assert all(i["lower"] <= i["estimate"] <= i["upper"] for i in r.intervals)
