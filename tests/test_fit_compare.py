"""AIC, AICc and the comparison of fits (fitting, step 6)."""
import json
import math

import pytest

import test_fit_profile as T
from epimodelstudio import fit_compare as CP, fit_data as FD, fit_obs as FO, fit_opt as OPT

BETA = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=3, seed=1)
BETA_GAMMA = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0), "gamma": dict(min=0.02, max=2.0, start=0.5)}, n_starts=4, seed=1)


def fitted(settings, spec=T.SPEC, data=T.DATA):
    return OPT.fit(FO.Likelihood(T.sir_model(), data, spec), settings)


@pytest.fixture(scope="module")
def two():
    return dict(one=fitted(BETA), two=fitted(BETA_GAMMA))


def test_information_follows_the_formulas(two):
    f = two["two"]
    i = CP.information(f)
    k, n, ll = 2, 12, f.loglik
    assert (i["k"], i["n"]) == (k, n)
    assert i["aic"] == pytest.approx(-2 * ll + 2 * k, abs=1e-9)
    assert i["aicc"] == pytest.approx(-2 * ll + 2 * k + 2 * k * (k + 1) / (n - k - 1), abs=1e-9)


def test_compare_ranks_gives_weights_and_a_statement(two):
    c = CP.compare(two)
    assert c["criterion"] == "AICc" and [r["delta"] for r in c["rows"]][0] == 0.0
    assert sum(r["weight"] for r in c["rows"]) == pytest.approx(1.0)
    r0, r1 = c["rows"]
    assert r1["weight"] / r0["weight"] == pytest.approx(math.exp(-0.5 * r1["delta"]), rel=1e-9)
    assert r0["name"] == "one"                                                      # gamma is known here: the extra parameter is not worth it
    assert "does not show that" in c["statement"] and any("less than about 2" in n for n in c["notes"])
    json.dumps(c)


def test_aicc_is_undefined_with_too_few_observations_and_aic_is_used():
    data = T.synth(T.SPEC, n=3)
    c = CP.compare(dict(one=fitted(BETA, data=data), two=fitted(BETA_GAMMA, data=data)))
    assert c["criterion"] == "AIC" and all(r["aicc"] is None or r["name"] == "one" for r in c["rows"])
    assert any("AICc is undefined" in n for n in c["notes"])


def test_counts_by_poisson_and_negative_binomial_are_comparable(two):
    pois = dict(series=[dict(name="cases", anchor="start", noise="poisson", reporting_fraction=0.4)])
    c = CP.compare(dict(negbin=two["one"], poisson=fitted(BETA, spec=pois)))
    assert len(c["rows"]) == 2


@pytest.mark.parametrize("make, msg", [
    (lambda: (T.SPEC, T.synth(T.SPEC, seed=9)), "different data"),
    (lambda: (dict(series=[dict(name="cases", anchor="start", noise="gaussian", sigma=50.0, reporting_fraction=0.4)]), T.DATA), "kind of likelihood"),
    (lambda: (dict(series=[dict(name="cases", anchor="end", noise="negbin", dispersion=0.02, reporting_fraction=0.4)]), T.DATA), "11 observations|differ"),
])
def test_incomparable_fits_are_refused_with_the_first_difference(two, make, msg):
    spec, data = make()
    other = fitted(BETA, spec=spec, data=data)
    with pytest.raises(OPT.FitError, match=msg):
        CP.compare(dict(a=two["one"], b=other))


def test_a_stopped_fit_or_one_on_a_bound_is_flagged_not_hidden(two):
    stopped = fitted(dict(BETA, time_budget_s=1e-9, n_starts=1))
    assert stopped.best is None
    with pytest.raises(OPT.FitError, match="no fitted optimum"):
        CP.compare(dict(a=two["one"], b=stopped))
    edge = fitted(dict(parameters={"beta": dict(min=0.05, max=0.3, start=0.2)}, n_starts=2, seed=1))
    c = CP.compare(dict(a=two["one"], b=edge))
    assert any("sits on a bound" in n for n in c["notes"])


def test_refusals_for_the_argument():
    for bad in (None, {}, {"a": 1}):
        with pytest.raises(OPT.FitError, match="at least two"):
            CP.compare(bad)
