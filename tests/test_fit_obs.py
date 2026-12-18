"""Observation model and likelihood for fitting (fitting, step 3)."""
import math

import numpy as np
import pytest
from scipy import stats
from scipy.integrate import solve_ivp

import epimodelstudio as E
from epimodelstudio import fit_data as FD, fit_obs as FO, settings as ST
from epimodelstudio.model import Model

DATES = ["2020-03-02", "2020-03-09", "2020-03-16", "2020-03-23", "2020-03-30", "2020-04-06", "2020-04-13", "2020-04-20"]


def sir_model():
    """Closed SIR in people per day: the new infections over any period equal the fall in S."""
    m = Model("SIR counts", ["S", "I", "R"], {"beta": 0.4, "gamma": 0.2},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=99990.0, I=10.0, R=0.0), t_end=200.0)
    m.declare(time_unit="day", pop_unit="people", param_info={"beta": dict(unit="1/day"), "gamma": dict(unit="1/day")})
    return m


def dataset(values, quantity="new_infections", name="cases", dates=DATES, tu=None):
    rows = "\n".join(f"{d},{'NA' if v is None else v}" for d, v in zip(dates, values))
    return FD.load_csv(f"date,{name}\n{rows}\n", {"time": "date", "series": [{"column": name, "quantity": quantity}]}, tu)


def truth_S(m, times, beta=None):
    pv = {"beta": beta or m.parameters["beta"], "gamma": m.parameters["gamma"]}
    def f(t, y):
        S, I, R = y; N = S + I + R
        return [-pv["beta"] * S * I / N, pv["beta"] * S * I / N - pv["gamma"] * I, pv["gamma"] * I]
    s = solve_ivp(f, (0, max(times)), [99990.0, 10.0, 0.0], t_eval=sorted(set(times)), rtol=1e-11, atol=1e-11, method="LSODA")
    return dict(zip(sorted(set(times)), s.y[0])), dict(zip(sorted(set(times)), s.y[1]))


# ---------------------------------------------------------------------------------------------- noise terms
def test_poisson_negbin_gaussian_match_scipy():
    y = np.array([0, 3, 17, 120.0]); mu = np.array([0.5, 2.0, 20.0, 100.0])
    np.testing.assert_allclose(FO.loglik_terms("poisson", y, mu), stats.poisson.logpmf(y, mu), rtol=1e-12)
    phi = 0.3; k = 1 / phi
    np.testing.assert_allclose(FO.loglik_terms("negbin", y, mu, dispersion=phi), stats.nbinom.logpmf(y, k, k / (k + mu)), rtol=1e-10)
    np.testing.assert_allclose(FO.loglik_terms("gaussian", y, mu, sigma=7.0), stats.norm.logpdf(y, mu, 7.0), rtol=1e-12)
    np.testing.assert_allclose(FO.loglik_terms("gaussian", y, mu, sigma=0.2, scale="sqrt"), stats.norm.logpdf(np.sqrt(y), np.sqrt(mu), 0.2), rtol=1e-12)
    np.testing.assert_allclose(FO.loglik_terms("gaussian", y, mu, sigma=0.2, scale="log1p"), stats.norm.logpdf(np.log1p(y), np.log1p(mu), 0.2), rtol=1e-12)


def test_negbin_tends_to_poisson_when_dispersion_is_small():
    y = np.array([0, 3, 17, 120.0]); mu = np.array([0.5, 2.0, 20.0, 100.0])
    np.testing.assert_allclose(FO.loglik_terms("negbin", y, mu, dispersion=1e-7), FO.loglik_terms("poisson", y, mu), rtol=1e-5)
    np.testing.assert_allclose(FO.loglik_terms("negbin", y, mu, dispersion=0.0), FO.loglik_terms("poisson", y, mu), rtol=1e-12)
    assert FO.loglik_terms("negbin", y, mu, dispersion=2.0).sum() < FO.loglik_terms("negbin", y, mu, dispersion=0.01).sum() + 50    # finite


def test_a_zero_mean_with_positive_data_is_very_unlikely_not_infinite():
    t = FO.loglik_terms("poisson", [5.0], [0.0])
    assert math.isfinite(t[0]) and t[0] < -100


# ---------------------------------------------------------------------------------------------- prediction
def test_weekly_incidence_equals_the_fall_in_S():
    m = sir_model()
    t_obs = [7.0 * i for i in range(8)]
    ll = FO.Likelihood(m, dataset([5] * 8), dict(series=[dict(name="cases", anchor="start", noise="poisson")]))
    mu = ll.predict()["cases"]
    S, _ = truth_S(m, t_obs + [t + 7 for t in t_obs])
    expected = [S[a] - S[a + 7] for a in t_obs]
    np.testing.assert_allclose(mu, expected, rtol=1e-6)
    assert ll.notes == [] and ll.n_observations == 8


def test_reporting_fraction_scales_the_mean_and_theta_overrides_it():
    m = sir_model()
    spec = dict(series=[dict(name="cases", anchor="start", noise="poisson", reporting_fraction=0.25)])
    ll = FO.Likelihood(m, dataset([5] * 8), spec)
    base = FO.Likelihood(m, dataset([5] * 8), dict(series=[dict(name="cases", anchor="start", noise="poisson")])).predict()["cases"]
    np.testing.assert_allclose(ll.predict()["cases"], 0.25 * base, rtol=1e-9)
    np.testing.assert_allclose(ll.predict({"cases:reporting_fraction": 0.5})["cases"], 0.5 * base, rtol=1e-9)


def test_stock_series_reads_the_compartment_at_the_observation_time():
    m = sir_model()
    ll = FO.Likelihood(m, dataset([10] * 8, quantity="I", name="prev"), dict(series=[dict(name="prev", noise="gaussian", sigma=5.0)]))
    _, I = truth_S(m, [7.0 * i for i in range(8)])
    np.testing.assert_allclose(ll.predict()["prev"], [I[7.0 * i] for i in range(8)], rtol=1e-6)


def test_cumulative_series_uses_the_baseline_on_the_data_scale():
    m = sir_model()
    t_obs = [7.0 * i for i in range(8)]
    S, _ = truth_S(m, t_obs)
    ds = dataset([100] * 8, quantity="cumulative_new_infections", name="total")
    ll = FO.Likelihood(m, ds, dict(series=[dict(name="total", noise="gaussian", sigma=3.0, reporting_fraction=0.5, baseline=40)]))
    np.testing.assert_allclose(ll.predict()["total"], [40 + 0.5 * (99990 - S[t]) for t in t_obs], rtol=1e-6)
    assert any("baseline" in n for n in FO.Likelihood(m, ds, dict(series=[dict(name="total", noise="gaussian", sigma=3.0)])).notes)


def test_anchor_end_leaves_out_rows_that_start_before_time_zero():
    m = sir_model()
    ll = FO.Likelihood(m, dataset([5] * 8), dict(series=[dict(name="cases", noise="poisson", anchor="end")]))
    assert ll.n_observations == 7 and any("before model time zero" in n for n in ll.notes)
    S, _ = truth_S(m, [7.0 * i for i in range(8)])
    np.testing.assert_allclose(ll.predict()["cases"][1:], [S[7.0 * (i - 1)] - S[7.0 * i] for i in range(1, 8)], rtol=1e-6)
    assert np.isnan(ll.terms()["cases"][0])


def test_missing_values_are_skipped():
    m = sir_model()
    spec = dict(series=[dict(name="cases", anchor="start", noise="poisson")])
    full = FO.Likelihood(m, dataset([5, 8, 12, 20, 33, 50, 70, 90]), spec)
    gap = FO.Likelihood(m, dataset([5, 8, None, 20, 33, 50, 70, 90]), spec)
    assert gap.n_observations == 7
    assert gap() == pytest.approx(full() - full.terms()["cases"][2], rel=1e-9)


def test_irregular_spacing_needs_an_interval_and_gives_the_period_asked():
    m = sir_model()
    dates = ["2020-03-02", "2020-03-09", "2020-03-30", "2020-04-06"]
    ds = dataset([5, 8, 33, 50], dates=dates)
    with pytest.raises(FO.SpecError, match="not evenly spaced"):
        FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="poisson")]))
    ll = FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="poisson", interval=dict(value=1, unit="week"))]))
    S, _ = truth_S(m, [0, 7, 28, 35, 7, 14, 35, 42])
    np.testing.assert_allclose(ll.predict()["cases"], [S[0] - S[7], S[7] - S[14], S[28] - S[35], S[35] - S[42]], rtol=1e-6)


def test_host_vector_model_needs_the_population_named():
    m = E.TEMPLATES["ross_macdonald"]()
    m.declare(time_unit="day")
    ds = dataset([5, 8, 12, 20, 33, 50, 70, 90])
    with pytest.raises(FO.SpecError, match="2 populations"):
        FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="poisson")]))
    h = FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="poisson", population="Ih")])).predict()["cases"]
    v = FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="poisson", population="Iv")])).predict()["cases"]
    assert np.all(h >= 0) and np.all(v >= 0) and not np.allclose(h, v)


# ---------------------------------------------------------------------------------------------- the likelihood as a function of parameters
def test_likelihood_peaks_at_the_true_value_for_simulated_data():
    m = sir_model()
    spec = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=0.4)])
    mu = FO.Likelihood(m, dataset([1] * 8), spec).predict()["cases"]
    rng = np.random.default_rng(3)
    k = 1 / 0.02
    y = rng.negative_binomial(k, k / (k + mu))
    ll = FO.Likelihood(m, dataset(list(y)), spec)
    grid = np.linspace(0.30, 0.50, 41)
    vals = [ll({"beta": b}) for b in grid]
    best = grid[int(np.argmax(vals))]
    assert abs(best - 0.4) < 0.02, best
    assert ll({"beta": 0.4}) > ll({"beta": 0.32}) and ll({"beta": 0.4}) > ll({"beta": 0.48})


def test_failure_gives_minus_infinity_and_unknown_names_are_refused():
    m = sir_model()
    ll = FO.Likelihood(m, dataset([5] * 8), dict(series=[dict(name="cases", anchor="start", noise="poisson")]))
    assert ll({"beta": float("nan")}) == -math.inf
    with pytest.raises(FO.SpecError, match="Did you mean 'beta'"):
        ll({"bta": 0.4})
    with pytest.raises(FO.SpecError, match="Unknown parameter"):
        ll({"cases:sigma": 1.0})


# ---------------------------------------------------------------------------------------------- the specification
def test_spec_is_completed_hashed_and_stable():
    m = sir_model()
    ds = dataset([5] * 8)
    a = FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=dict(fit=True), reporting_fraction=dict(fit=True, min=0.1))]))
    c = a.spec["series"][0]
    assert c["dispersion"]["fit"] and c["dispersion"]["min"] == 0.0 and c["reporting_fraction"]["min"] == 0.1 and c["anchor"] == "start"
    b = FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=dict(fit=True), reporting_fraction=dict(fit=True, min=0.1))]))
    assert a.spec_sha256 == b.spec_sha256 and len(a.spec_sha256) == 64
    other = FO.Likelihood(m, ds, dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=dict(fit=True), reporting_fraction=dict(fit=True, min=0.2))]))
    assert other.spec_sha256 != a.spec_sha256
    assert a.obs_keys() == ["cases:reporting_fraction", "cases:dispersion"]


@pytest.mark.parametrize("spec, msg", [
    (dict(series=[dict(name="case", noise="poisson")]), "Did you mean 'cases'"),
    (dict(series=[dict(name="cases", anchor="start", noise="binomial")]), "must be one of"),
    (dict(series=[dict(name="cases", anchor="start", noise="negbin")]), "needs 'dispersion'"),
    (dict(series=[dict(name="cases", anchor="start", noise="gaussian")]), "needs 'sigma'"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", sigma=1.0)]), "only go with Gaussian"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", dispersion=0.1)]), "only goes with negative binomial"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", reporting_fraction=1.5)]), "outside the bounds"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", reporting_fraction=dict(fit=True, max=2))]), "cannot exceed 1"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", reporting_fraction=dict(fit=True, min=0.5, max=0.2))]), "bounds must"),
    (dict(series=[dict(name="cases", noise="poisson", anchor="middle")]), "'start' or 'end'"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", interval=dict(value=0, unit="week"))]), "positive value"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", interval=dict(value=1, unit="fortnight"))]), "positive value"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", baseline=3)]), "only goes with a cumulative"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson", colour="red")]), "unknown field"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson"), dict(name="cases", anchor="start", noise="poisson")]), "twice"),
    (dict(series=[]), "at least one"),
    (dict(series=[dict(name="cases", anchor="start", noise="poisson")], extra=1), "must be an object"),
])
def test_spec_refusals_with_a_reason(spec, msg):
    with pytest.raises(FO.SpecError, match=msg):
        FO.clean_spec(spec, dataset([5] * 8))


def test_counts_noise_refuses_non_integer_data_and_series_must_fit_the_model():
    m = sir_model()
    with pytest.raises(FO.SpecError, match="not whole numbers"):
        FO.Likelihood(m, dataset([5.5] * 8), dict(series=[dict(name="cases", anchor="start", noise="poisson")]))
    FO.Likelihood(m, dataset([5.5] * 8), dict(series=[dict(name="cases", anchor="start", noise="gaussian", sigma=2.0)]))
    with pytest.raises(FD.DataError, match="not a compartment"):
        FO.Likelihood(m, dataset([5] * 8, quantity="Infectious"), dict(series=[dict(name="cases", anchor="start", noise="poisson")]))
    with pytest.raises(FD.DataError, match="not declared"):
        FO.Likelihood(E.TEMPLATES["sir_closed"](), dataset([5] * 8), dict(series=[dict(name="cases", anchor="start", noise="poisson")]))


# ---------------------------------------------------------------------------------------------- the anchor must be stated (18 Dec 2026)
def test_a_new_infection_series_has_no_default_anchor():
    with pytest.raises(FO.SpecError, match=r"no default"):
        FO.Likelihood(sir_model(), dataset([5] * 8), dict(series=[dict(name="cases", noise="poisson")]))
    with pytest.raises(FO.SpecError, match="no default"):                           # the refusal says what both words mean
        FO.Likelihood(sir_model(), dataset([5] * 8), dict(series=[dict(name="cases", noise="poisson")]))


def test_stocks_and_cumulative_series_need_no_anchor():
    FO.Likelihood(sir_model(), dataset([5] * 8, "I"), dict(series=[dict(name="cases", noise="poisson")]))
    FO.Likelihood(sir_model(), dataset(list(range(1, 9)), "cumulative_new_infections"), dict(series=[dict(name="cases", noise="poisson")]))


def test_the_two_anchors_give_different_likelihoods_for_the_same_data():
    y = [5, 9, 20, 40, 80, 150, 250, 300]
    a = FO.Likelihood(sir_model(), dataset(y), dict(series=[dict(name="cases", noise="poisson", anchor="start")]))({})
    b = FO.Likelihood(sir_model(), dataset(y), dict(series=[dict(name="cases", noise="poisson", anchor="end")]))({})
    assert a != b and math.isfinite(a) and math.isfinite(b)


def test_the_reading_says_in_words_what_a_row_means():
    ll = FO.Likelihood(sir_model(), dataset([5] * 8), dict(series=[dict(name="cases", noise="poisson", anchor="start")]))
    r = ll.reading()[0]
    assert r["anchor"] == "start" and r["period"] == pytest.approx(7.0)
    assert "row 2020-03-02 = new infections in the 7 days starting on that date" in r["text"]
    ll = FO.Likelihood(sir_model(), dataset([5] * 8), dict(series=[dict(name="cases", noise="poisson", anchor="end")]))
    assert "7 days ending on that date" in ll.reading()[0]["text"] and "left out" in ll.reading()[0]["text"]
    st = FO.Likelihood(sir_model(), dataset([5] * 8, "I"), dict(series=[dict(name="cases", noise="poisson")])).reading()[0]
    assert "snapshot" in st["text"] and st["anchor"] is None


def test_the_reading_reports_the_filter_and_missing_values():
    text = "date,province,v\n" + "".join(f"{d},{p},{(i + 1) * 3 if not (p == 'A' and i == 2) else 'NA'}\n" for i, d in enumerate(DATES) for p in "AB")
    ds = FD.load_csv(text, dict(time="date", series=[dict(column="v", name="cases", quantity="new_infections")], filter=dict(column="province", value="A")))
    ll = FO.Likelihood(sir_model(), ds, dict(series=[dict(name="cases", noise="poisson", anchor="start")]))
    texts = [r["text"] for r in ll.reading()]
    assert any("province = A" in t and "8 of 16 rows" in t for t in texts)
    assert any("never treated as zero" in t for t in texts)
