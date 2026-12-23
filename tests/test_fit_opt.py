"""The optimiser for fitting (fitting, step 4): recovery of known values, records, bounds, budgets, refusals."""
import json
import math

import numpy as np
import pytest

from epimodelstudio import fit_data as FD, fit_obs as FO, fit_opt as OPT
from epimodelstudio.model import Model

DATES = [f"2020-{m:02d}-{d:02d}" for m, d in [(3, 2), (3, 9), (3, 16), (3, 23), (3, 30), (4, 6), (4, 13), (4, 20), (4, 27), (5, 4), (5, 11), (5, 18)]]


def sir_model(beta=0.4, gamma=0.2, I0=10.0):
    m = Model("SIR counts", ["S", "I", "R"], {"beta": beta, "gamma": gamma},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=100000.0 - I0, I=I0, R=0.0), t_end=200.0)
    m.declare(time_unit="day", pop_unit="people", param_info={"beta": dict(unit="1/day"), "gamma": dict(unit="1/day")})
    return m


def to_dataset(values, name="cases", quantity="new_infections"):
    rows = "\n".join(f"{d},{v}" for d, v in zip(DATES, values))
    return FD.load_csv(f"date,{name}\n{rows}\n", {"time": "date", "series": [{"column": name, "quantity": quantity}]})


def synth(truth_model, spec, theta=None, seed=3, phi=0.02):
    """Data drawn from the model itself with negative binomial noise (phi) at the true values."""
    ll = FO.Likelihood(truth_model, to_dataset([1] * len(DATES)), spec)
    mu = ll.predict(theta)["cases"]
    k = 1 / phi
    y = np.random.default_rng(seed).negative_binomial(k, k / (k + mu))
    return to_dataset([int(v) for v in y])


SPEC = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=0.4)])
DATA = synth(sir_model(), SPEC)


def likelihood(model=None, spec=SPEC, data=DATA):
    return FO.Likelihood(model or sir_model(), data, spec)


FIT_BETA = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.2)}, n_starts=4, seed=1)


# ---------------------------------------------------------------------------------------------- transforms
@pytest.mark.parametrize("scale", ["log", "linear"])
def test_transform_round_trip_and_the_bounds_cannot_be_crossed(scale):
    f = OPT.Free("x", "parameter", 0.01, 10.0, 0.5, scale)
    for x in [0.0100001, 0.1, 0.5, 3.0, 9.99]:
        assert f.from_u(f.to_u(x)) == pytest.approx(x, rel=1e-6)
    assert 0.01 <= f.from_u(-1e6) and f.from_u(1e6) <= 10.0
    assert 0.01 < f.from_u(f.to_u(0.01)) < 0.0101                                   # a start on the bound is nudged inside


def test_default_scales():
    ll = likelihood()
    frees, _ = OPT.clean_settings(dict(parameters={"beta": dict(min=0.01, max=10, start=0.5), "gamma": dict(min=0.1, max=0.5, start=0.2)}), ll)
    assert [f.scale for f in frees] == ["log", "linear"]
    spec = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=dict(fit=True), reporting_fraction=dict(fit=True, min=0.01, max=1, start=0.3))])
    frees, _ = OPT.clean_settings(dict(parameters={"beta": dict(min=0.1, max=2, start=0.5)}), likelihood(spec=spec))
    assert [(f.key, f.kind, f.scale) for f in frees][1:] == [("cases:reporting_fraction", "observation", "linear"), ("cases:dispersion", "observation", "linear")]


# ---------------------------------------------------------------------------------------------- recovery
def test_recovers_beta_and_is_at_least_as_good_as_the_truth():
    ll = likelihood()
    r = OPT.fit(ll, FIT_BETA)
    assert r.status == "complete"
    assert r.theta["beta"] == pytest.approx(0.4, abs=0.02)
    assert r.loglik >= ll({"beta": 0.4}) - 1e-6
    assert r.at_bound == [] and r.gradient_max < 0.1
    assert all(c["status"] == "pass" for c in r.checks), r.checks


def test_recovers_two_parameters():
    r = OPT.fit(likelihood(), dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0), "gamma": dict(min=0.02, max=2.0, start=0.5)}, n_starts=6, seed=2))
    assert r.theta["beta"] == pytest.approx(0.4, rel=0.15) and r.theta["gamma"] == pytest.approx(0.2, rel=0.15)
    assert r.loglik >= likelihood()({"beta": 0.4, "gamma": 0.2}) - 1e-6


def test_fits_the_reporting_fraction_when_beta_is_known():
    spec = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=dict(fit=True, min=0.05, max=1.0, start=0.8))])
    r = OPT.fit(likelihood(spec=spec), dict(n_starts=3, seed=1))
    assert r.theta["cases:reporting_fraction"] == pytest.approx(0.4, rel=0.05)


def test_fits_an_initial_value():
    data = synth(sir_model(I0=30.0), SPEC)
    r = OPT.fit(likelihood(sir_model(I0=10.0), data=data), dict(initial={"I": dict(min=1, max=1000, start=10)}, n_starts=4, seed=1))
    assert r.theta["init:I"] == pytest.approx(30.0, rel=0.25)


def test_a_parameter_pushed_against_its_bound_is_reported():
    r = OPT.fit(likelihood(), dict(parameters={"beta": dict(min=0.05, max=0.3, start=0.2)}, n_starts=3, seed=1))
    assert [b["key"] for b in r.at_bound] == ["beta"] and r.at_bound[0]["side"] == "upper"
    assert r.theta["beta"] <= 0.3 and r.theta["beta"] > 0.299


# ---------------------------------------------------------------------------------------------- records, seeds, budgets
def test_every_start_is_recorded_and_the_first_is_the_given_start():
    r = OPT.fit(likelihood(), FIT_BETA)
    d = r.to_dict()
    assert len(d["starts"]) == 4 and d["starts"][0]["start"]["beta"] == pytest.approx(1.2, rel=1e-9)
    assert all({"index", "start", "end", "loglik", "start_loglik", "nfev", "status"} <= set(s) for s in d["starts"])
    assert d["n_starts_at_best"] >= 3 and "starts" in (d["agreement"] or "starts")
    assert len(d["settings_sha256"]) == len(d["spec_sha256"]) == len(d["data_sha256"]) == len(d["model_sha256"]) == 64
    json.dumps(d)                                                                  # plain data: no numpy, no infinity


def test_same_seed_same_result_different_seed_different_starts():
    a, b = OPT.fit(likelihood(), FIT_BETA), OPT.fit(likelihood(), FIT_BETA)
    assert a.theta == b.theta and a.loglik == b.loglik
    assert [s["start"] for s in a.starts] == [s["start"] for s in b.starts]
    c = OPT.fit(likelihood(), dict(FIT_BETA, seed=7))
    assert [s["start"] for s in c.starts][1:] != [s["start"] for s in a.starts][1:]
    assert c.theta["beta"] == pytest.approx(a.theta["beta"], rel=1e-3)
    assert c.settings_sha256 != a.settings_sha256


def test_progress_is_reported_after_each_start():
    seen = []
    OPT.fit(likelihood(), FIT_BETA, progress=lambda i, n, best, el: seen.append((i, n, best is not None)))
    assert seen == [(0, 4, True), (1, 4, True), (2, 4, True), (3, 4, True)]


def test_time_budget_stops_the_fit_and_keeps_the_best_point_found():
    r = OPT.fit(likelihood(), dict(FIT_BETA, time_budget_s=0.05))
    assert r.status == "stopped: time budget" and len(r.starts) < 4
    assert r.theta is not None or all("loglik" not in s for s in r.starts)


def test_cancel_stops_the_fit_and_says_so():
    calls = {"n": 0}
    def cancel():
        calls["n"] += 1
        return calls["n"] > 40
    r = OPT.fit(likelihood(), FIT_BETA, cancel=cancel)
    assert r.status == "stopped: cancelled" and r.theta is not None
    assert "stopped" in r.starts[-1]["status"]


def test_the_evaluation_limit_is_reported():
    r = OPT.fit(likelihood(), dict(FIT_BETA, max_evaluations=6, n_starts=1))
    assert r.starts[0]["status"] == "maximum evaluations" and r.starts[0]["nfev"] <= 6


# ---------------------------------------------------------------------------------------------- units and bounds from the model
def test_bounds_with_a_unit_are_converted_to_the_model_time_unit():
    frees, _ = OPT.clean_settings(dict(parameters={"beta": dict(min=0.7, max=14, start=2.8, unit="1/week")}), likelihood())
    assert (frees[0].lo, frees[0].hi, frees[0].start) == pytest.approx((0.1, 2.0, 0.4))


def test_bounds_default_to_the_range_the_model_declares():
    m = sir_model()
    m.declare(param_info={"beta": dict(unit="1/day", min=0.1, max=1.0), "gamma": dict(unit="1/day")})
    frees, _ = OPT.clean_settings(dict(parameters={"beta": dict(start=0.4)}), likelihood(m))
    assert (frees[0].lo, frees[0].hi) == (0.1, 1.0)
    with pytest.raises(OPT.FitError, match="finite bounds"):
        OPT.clean_settings(dict(parameters={"gamma": dict(start=0.2)}), likelihood(m))


@pytest.mark.parametrize("settings, msg", [
    (dict(), "Nothing is set to be fitted"),
    (dict(parameters={"bta": dict(min=0.1, max=1, start=0.4)}), "Did you mean 'beta'"),
    (dict(parameters={"beta": 0.4}), "give an object"),
    (dict(parameters={"beta": dict(min=0.1)}), "finite bounds"),
    (dict(parameters={"beta": dict(min=1, max=0.1, start=0.5)}), "must be below"),
    (dict(parameters={"beta": dict(min=0.1, max=1, start=2)}), "outside the bounds"),
    (dict(parameters={"beta": dict(min=0, max=1, start=0.5, scale="log")}), "above 0"),
    (dict(parameters={"beta": dict(min=0.1, max=1, start=0.5, scale="cube")}), "'log' or 'linear'"),
    (dict(parameters={"beta": dict(min=0.1, max=1, start=0.5, colour=1)}), "unknown field"),
    (dict(parameters={"beta": dict(min=0.1, max=1, start=0.5, unit="1/fortnight")}), "Unknown unit"),
    (dict(initial={"X": dict(min=1, max=2, start=1)}), "not a compartment"),
    (dict(parameters={"beta": dict(min=0.1, max=1, start=0.5)}, n_starts=0), "at least 1"),
    (dict(parameters={"beta": dict(min=0.1, max=1, start=0.5)}, time_budget_s=0), "positive number"),
    (dict(parameters={"beta": dict(min=0.1, max=1, start=0.5)}, speed=3), "Unknown setting"),
])
def test_settings_refusals_with_a_reason(settings, msg):
    with pytest.raises(OPT.FitError, match=msg):
        OPT.clean_settings(settings, likelihood())


def test_a_model_that_cannot_be_simulated_anywhere_fails_cleanly():
    class Dead:
        def __init__(self, ll): self.__dict__.update(ll.__dict__); self._ll = ll
        def __call__(self, theta=None): return -math.inf
    ll = likelihood()
    dead = Dead(ll)
    dead.__class__ = type("DeadLL", (FO.Likelihood,), {"__call__": lambda self, theta=None: -math.inf})
    r = OPT.fit(dead, dict(FIT_BETA, n_starts=2))
    assert r.theta is None and r.loglik is None and r.checks == []
    assert all(s["status"].startswith("failed") for s in r.starts)


# ---------------------------------------------------------------------------------------------- convergence check
def _quad(a, x0=0.0, cubic=0.0):
    def f(u):
        x = np.asarray(u, float) - x0
        return float(0.5 * np.sum(np.asarray(a) * x ** 2) + cubic / 6 * np.sum(x ** 3))
    return f


def test_a_sharp_converged_optimum_passes_though_a_fixed_step_would_see_a_gradient():
    f = _quad([5e6], cubic=1e8)                                   # standard deviation 4e-4, below the old fixed step of 1e-3
    old = (f([1e-3]) - f([-1e-3])) / 2e-3
    assert abs(old) > 0.1                                          # the old rule would have failed this optimum
    gmax, dec, note = OPT._convergence(f, np.array([0.0]))
    assert dec < 1e-3 < OPT.CONVERGED_DECREMENT


def test_an_unconverged_point_fails_in_proportion_to_what_it_could_still_gain():
    f = _quad([5e6, 1e3], x0=np.array([0.3, -0.2]))
    near = OPT._convergence(f, np.array([0.3 + 1e-5, -0.2 + 1e-3]))[1]
    far = OPT._convergence(f, np.array([0.3 + 0.01, -0.2]))[1]
    assert near < OPT.CONVERGED_DECREMENT < far
    assert far == pytest.approx(0.5 * 5e6 * 0.01 ** 2, rel=1e-3)   # the Newton decrement of a quadratic is its exact remaining gain


def test_a_correlated_pair_is_judged_by_its_joint_curvature():
    A = np.array([[4e6, 3.9e6], [3.9e6, 4e6]])
    f = lambda u: float(0.5 * np.asarray(u) @ A @ np.asarray(u))
    d = np.array([1e-4, -1e-4])                                     # along the sharp ridge direction
    assert OPT._convergence(f, d)[1] == pytest.approx(0.5 * d @ A @ d, rel=1e-3)


def test_a_flat_direction_with_a_real_slope_fails_and_a_flat_one_without_passes():
    flat_bad = lambda u: float(0.5 * 1e3 * u[0] ** 2 + 1.0 * u[1])           # minus log-likelihood still falling along u1
    flat_ok = lambda u: float(0.5 * 1e3 * u[0] ** 2 + 0.01 * u[1])
    assert OPT._convergence(flat_bad, np.zeros(2))[1] == float("inf")
    assert OPT._convergence(flat_ok, np.zeros(2))[1] < OPT.CONVERGED_DECREMENT


def test_negative_curvature_is_not_a_maximum():
    f = lambda u: float(-0.5 * 1e3 * u[0] ** 2 + 0.5 * 1e3 * u[1] ** 2)
    assert OPT._convergence(f, np.zeros(2))[1] == float("inf")


def test_a_real_high_count_fit_is_judged_converged():
    m = Model("big SIR", ["S", "I", "R"], {"beta": 0.4, "gamma": 0.2},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=5e6 - 50, I=50.0, R=0.0), t_end=200.0)
    m.declare(time_unit="day", pop_unit="people", param_info={"beta": dict(unit="1/day"), "gamma": dict(unit="1/day")})
    spec = dict(series=[dict(name="cases", anchor="start", noise="poisson")])
    mu = FO.Likelihood(m, to_dataset([1] * len(DATES)), spec).predict({"beta": 0.4})["cases"]
    data = to_dataset([int(round(v)) for v in mu])
    ll = FO.Likelihood(m, data, spec)
    r = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=0.9), "gamma": dict(min=0.05, max=1.0, start=0.3)}, n_starts=4, seed=1))
    row = {c["key"]: c for c in r.checks}["gradient"]
    assert row["status"] == "pass", row
    assert r.newton_decrement < OPT.CONVERGED_DECREMENT and r.convergence_note
