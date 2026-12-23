"""A fitted or fixed time origin: model time zero lies `origin` before the first data row (fitting, 'fitted start date')."""
import numpy as np
import pytest
from scipy.integrate import solve_ivp

from epimodelstudio import fit_data as FD, fit_ident as ID, fit_obs as FO, fit_opt as OPT
from epimodelstudio.model import Model

DATES = ["2020-03-02", "2020-03-09", "2020-03-16", "2020-03-23", "2020-03-30", "2020-04-06", "2020-04-13", "2020-04-20"]
ELAPSED = [0, 7, 14, 21, 28, 35, 42, 49]
POP = 100000.0


def sir():
    m = Model("SIR", ["S", "I", "R"], {"beta": 0.4, "gamma": 0.2},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=POP - 10.0, I=10.0, R=0.0), t_end=200.0)
    m.declare(time_unit="day", pop_unit="people", param_info={"beta": dict(unit="1/day"), "gamma": dict(unit="1/day")})
    return m


def states(times, beta=0.4):
    def f(t, y):
        S, I, R = y
        return [-beta * S * I / POP, beta * S * I / POP - 0.2 * I, 0.2 * I]
    ts = sorted(set(times))
    s = solve_ivp(f, (0, max(times)), [POP - 10.0, 10.0, 0.0], t_eval=ts, rtol=1e-11, atol=1e-11, method="LSODA")
    return dict(zip(ts, s.y.T))


def data(values, quantity="I", name="obs"):
    rows = "\n".join(f"{d},{v}" for d, v in zip(DATES, values))
    return FD.load_csv(f"date,{name}\n{rows}\n", {"time": "date", "series": [{"column": name, "quantity": quantity}]}, "day")


def spec(origin=None, **kw):
    out = dict(series=[dict(name="obs", noise="poisson", **kw)])
    if origin is not None:
        out["origin"] = origin
    return out


def expected_I(d):
    st = states([e + d for e in ELAPSED])
    return np.array([st[e + d][1] for e in ELAPSED])


# --------------------------------------------------------------------------------------------- the specification
def test_a_specification_without_an_origin_is_unchanged():
    ds = data([10] * 8)
    c = FO.clean_spec(spec(), ds)
    assert set(c) == {"series"}                                  # the hash of every earlier specification stays the same
    assert FO.spec_sha256(c) == FO.spec_sha256(FO.clean_spec(spec(), ds))


def test_an_origin_is_part_of_the_cleaned_specification_and_the_hash():
    ds = data([10] * 8)
    a, b = FO.clean_spec(spec(5.0), ds), FO.clean_spec(spec(6.0), ds)
    assert a["origin"] == dict(value=5.0, fit=False, min=0.0, max=1e6, start=5.0)
    assert FO.spec_sha256(a) != FO.spec_sha256(b) != FO.spec_sha256(FO.clean_spec(spec(), ds))


@pytest.mark.parametrize("bad", [dict(fit=True), dict(value=-1.0), dict(value=5.0, min=6.0, max=9.0), dict(value=5.0, fit=True, max=4.0), dict(value=5, colour="red"), True])
def test_a_bad_origin_is_refused(bad):
    with pytest.raises(FO.SpecError):
        FO.clean_spec(spec(bad), data([10] * 8))


def test_a_fitted_origin_needs_a_largest_value():
    with pytest.raises(FO.SpecError) as e:
        FO.clean_spec(spec(dict(fit=True)), data([10] * 8))
    assert "max" in str(e.value)


def test_a_model_parameter_called_origin_is_refused():
    m = sir()
    m.parameters["origin"] = 1.0
    with pytest.raises(Exception):
        FO.Likelihood(m, data([10] * 8), spec(5.0))


# --------------------------------------------------------------------------------------------- what the likelihood predicts
def test_with_an_origin_the_first_row_is_read_that_long_after_model_time_zero():
    for d in (0.0, 12.0, 30.5):
        ll = FO.Likelihood(sir(), data([10] * 8), spec(d))
        np.testing.assert_allclose(ll.predict()["obs"], expected_I(d), rtol=1e-6)


def test_the_origin_can_be_set_in_the_call_when_it_is_in_the_specification():
    ll = FO.Likelihood(sir(), data([10] * 8), spec(dict(value=0.0, fit=True, min=0.0, max=60.0, start=3.0)))
    np.testing.assert_allclose(ll.predict({"origin": 12.0})["obs"], expected_I(12.0), rtol=1e-6)
    assert ll({"origin": 12.0}) != ll({"origin": 2.0})
    assert "origin" in ll.obs_keys()


def test_the_origin_key_is_unknown_when_the_specification_has_none():
    ll = FO.Likelihood(sir(), data([10] * 8), spec())
    with pytest.raises(FO.SpecError):
        ll.predict({"origin": 3.0})


def test_new_infections_are_counted_over_the_period_after_the_shifted_row_time():
    d = 9.0
    ll = FO.Likelihood(sir(), data([10] * 8, "new_infections"), spec(d, anchor="start"))
    times = [e + d for e in ELAPSED] + [e + d + 7 for e in ELAPSED]
    st = states(times)
    want = np.array([st[e + d][0] - st[e + d + 7][0] for e in ELAPSED])
    np.testing.assert_allclose(ll.predict()["obs"], want, rtol=1e-5)


def test_a_cumulative_series_counts_from_model_time_zero_not_from_the_first_row():
    d = 14.0
    ll = FO.Likelihood(sir(), data([10, 20, 30, 40, 60, 80, 100, 130], "cumulative_new_infections"), spec(d, baseline=0))
    st = states([e + d for e in ELAPSED])
    want = np.array([(POP - 10.0) - st[e + d][0] for e in ELAPSED])
    np.testing.assert_allclose(ll.predict()["obs"], want, rtol=1e-5)


def test_the_smooth_curve_follows_the_origin():
    ll = FO.Likelihood(sir(), data([10] * 8), spec(dict(value=0.0, fit=True, min=0.0, max=60.0, start=3.0)))
    cur = ll.curve({"origin": 15.0}, n=8)
    np.testing.assert_allclose(cur["series"]["obs"], ll.predict({"origin": 15.0})["obs"], rtol=1e-5)
    assert not np.allclose(cur["series"]["obs"], ll.curve({"origin": 0.0}, n=8)["series"]["obs"], rtol=0.05)


def test_rows_left_out_by_an_end_anchor_do_not_depend_on_the_origin_being_fitted():
    s = dict(series=[dict(name="obs", noise="poisson", anchor="end")], origin=dict(value=0.0, fit=True, min=0.0, max=20.0, start=5.0))
    ll = FO.Likelihood(sir(), data([10] * 8, "new_infections"), s)
    n = ll.n_observations
    assert ll({"origin": 0.0}) > -np.inf and ll({"origin": 15.0}) > -np.inf
    assert ll.n_observations == n == 7 and any("left out" in x for x in ll.notes)
    fixed = dict(series=[dict(name="obs", noise="poisson", anchor="end")], origin=10.0)
    assert FO.Likelihood(sir(), data([10] * 8, "new_infections"), fixed).n_observations == 8     # the first period now starts after model time zero


def test_the_reading_says_when_the_epidemic_started():
    fitted = FO.Likelihood(sir(), data([10] * 8), spec(dict(value=0.0, fit=True, min=0.0, max=60.0, start=3.0)))
    assert any("up to 60 day before the first row" in r["text"] and "fitted" in r["text"] for r in fitted.reading())
    fixed = FO.Likelihood(sir(), data([10] * 8), spec(12.0))
    assert any("Model time zero is 12 day before the first row" in r["text"] for r in fixed.reading())
    assert not any(r["name"] == "(origin)" for r in FO.Likelihood(sir(), data([10] * 8), spec()).reading())


# --------------------------------------------------------------------------------------------- fitting it
def test_the_fit_recovers_a_start_that_came_before_the_first_row():
    truth = 17.0
    ll0 = FO.Likelihood(sir(), data(np.round(expected_I(truth)).astype(int).tolist()), spec(dict(value=3.0, fit=True, min=0.0, max=60.0, start=3.0)))
    r = OPT.fit(ll0, dict(n_starts=4, seed=1))
    assert r.status == "complete" and r.theta["origin"] == pytest.approx(truth, abs=0.5)
    assert r.at_bound == [] and all(c["status"] == "pass" for c in r.checks), r.checks
    zero = FO.Likelihood(sir(), data(np.round(expected_I(truth)).astype(int).tolist()), spec())
    assert r.loglik > zero() + 50.0                                  # a start at the first row cannot match these counts


def test_a_fitted_origin_is_covered_by_the_identifiability_test():
    fr = OPT.Free("origin", "observation", 0.0, 60.0, 3.0, "linear")
    assert ID._covers(fr) is True


def test_origin_and_the_initial_infected_are_nearly_confounded_in_early_growth_and_the_test_shows_it():
    s = spec(dict(value=3.0, fit=True, min=0.0, max=40.0, start=3.0))
    ll = FO.Likelihood(sir(), data(np.round(expected_I(10.0)).astype(int).tolist()), s)
    r = OPT.fit(ll, dict(initial={"I": dict(min=1.0, max=1000.0, start=10.0)}, n_starts=4, seed=1))
    d = ID.identify_fit(r, n_points=6, seed=1).to_dict()
    assert d["quantities"] == ["init:I", "origin"]                   # the origin enters the test
    assert d["weakest_ratio_min"] < 1e-2                              # an earlier start with fewer infected looks almost the same


def test_random_points_with_unstable_derivatives_are_left_out(monkeypatch):
    """A random point whose two step sizes disagree is not used, and the result says so."""
    import json
    from epimodelstudio import fit_job as FJ, fit_opt as OPT, fit_ident as ID
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "validation", "boarding_school_flu", "job.json")
    j = json.load(open(path))
    p = FJ.parse_job(j)
    ll = p[2]
    frees, _ = OPT.clean_settings(j["settings"], ll)
    real = ID.IDENT["consistency_tol"]
    monkeypatch.setitem(ID.IDENT, "consistency_tol", 1e-12)      # every random point now counts as unstable
    res = ID.identify(ll, frees, theta=None, n_points=2, seed=1)
    assert res.n_random == 0
    assert any("left out" in n for n in res.notes)
    assert real == 1e-2
