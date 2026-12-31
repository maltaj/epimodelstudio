"""Parameter sets inside the likelihood region, bands, and R0 over the sets (fitting, step 6)."""
import json
import math

import numpy as np
import pytest

import test_fit_profile as T
from epimodelstudio import fit_opt as OPT, fit_region as RG, report


def bivariate_sets(n=600, **kw):
    return RG.sample_region(T.bivariate_fit(), n_sets=n, **kw)


# ---------------------------------------------------------------------------------------------- the sampler
def test_every_set_is_inside_the_region_and_the_estimate_is_the_first():
    r = bivariate_sets(200)
    assert r.status == "complete" and r.n_sets == 200 and len(r.sets) == 201
    assert r.sets[0]["theta"] == pytest.approx(dict(a=1.0, b=2.0), abs=1e-9)
    assert all(s["loglik"] >= -r.drop - 1e-9 for s in r.sets)
    assert r.checks[0]["status"] == "pass"
    assert r.drop == pytest.approx(2.9957, abs=1e-3)                                # chi-square, 2 d.f., 95 %, halved: the JOINT region


def test_the_sets_fill_the_ellipse_uniformly_and_reach_its_edges():
    r = bivariate_sets(600, thin=3)
    pts = np.array([[s["theta"]["a"], s["theta"]["b"]] for s in r.sets]) - T.MU
    d2 = np.einsum("ij,jk,ik->i", pts, T.PREC, pts)
    R2 = 2 * r.drop
    assert np.all(d2 <= R2 + 1e-6)
    assert 0.4 < np.mean(d2 <= R2 / 2) < 0.6                                        # uniform in an ellipse: half the area inside d2 <= R2/2
    half = math.sqrt(R2 * T.SIGMA[0, 0])
    assert pts[:, 0].max() > 0.8 * half and pts[:, 0].min() < -0.8 * half
    assert pts[:, 0].max() < half + 1e-3 and pts[:, 0].min() > -half - 1e-3         # an inner estimate: never outside the true edge
    assert abs(pts[:, 0].mean()) < 0.3


def test_same_seed_same_sets_different_seed_different_sets():
    a, b, c = bivariate_sets(50), bivariate_sets(50), bivariate_sets(50, seed=2)
    assert a.sets == b.sets and a.sets != c.sets


def test_sets_stay_inside_the_bounds_when_the_region_is_larger_than_the_box():
    flat = lambda t: -1e-6 * (t["a"] ** 2 + t["b"] ** 2)
    frees = [OPT.Free("a", "parameter", -1, 3, 0.0, "linear"), OPT.Free("b", "parameter", 0.01, 100, 1.0, "log")]
    r = RG.sample_region(T.stand_in(flat, frees, dict(a=0.0, b=1.0), 0.0), n_sets=300)
    a = np.array([s["theta"]["a"] for s in r.sets]); b = np.array([s["theta"]["b"] for s in r.sets])
    assert a.min() >= -1 and a.max() <= 3 and b.min() >= 0.01 and b.max() <= 100
    assert a.min() < -0.8 and a.max() > 2.6 and b.min() < 0.05 and b.max() > 20           # the whole box is reached
    assert np.corrcoef(np.log(b), (a + 1) / 4)[0, 1] ** 2 < 0.1                            # log scale: uniform in log b, not in b


def test_time_budget_cancel_and_refusals():
    r = bivariate_sets(500, time_budget_s=1e-9)
    assert r.status == "stopped: time budget" and r.n_sets == 0
    seen = []
    r = bivariate_sets(500, progress=lambda i, n, el: seen.append(i), cancel=lambda: len(seen) >= 20)
    assert r.status == "stopped: cancelled" and 15 <= r.n_sets <= 25
    for kw, msg in ((dict(level=0.2), "'level'"), (dict(n_sets=0), "'n_sets'"), (dict(thin=0), "'thin'"), (dict(seed=-1), "'seed'")):
        with pytest.raises(OPT.FitError, match=msg):
            RG.sample_region(T.bivariate_fit(), **kw)


# ---------------------------------------------------------------------------------------------- bands and R0 on a real fit
@pytest.fixture(scope="module")
def sir():
    ll = T.FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=3, seed=1))
    return ll, fit, RG.sample_region(fit, n_sets=150)


def test_curve_at_the_data_times_equals_the_prediction(sir):
    ll, fit, _ = sir
    c = ll.curve(fit.theta, n=12)
    assert np.allclose(c["times"], ll.t)
    assert c["series"]["cases"] == pytest.approx(ll.predict(fit.theta)["cases"], rel=1e-6)
    ext = ll.curve(fit.theta, n=50, extend=0.5)
    assert ext["times"][-1] == pytest.approx(ll.t[-1] + 0.5 * (ll.t[-1] - ll.t[0])) and len(ext["series"]["cases"]) == 50


def test_the_band_surrounds_the_estimate_and_the_true_curve(sir):
    ll, fit, rs = sir
    b = rs.bands(n=60)["series"]["cases"]
    lo, est, hi = (np.array(b[k]) for k in ("lower", "estimate", "upper"))
    assert np.all(lo <= est + 1e-9) and np.all(est <= hi + 1e-9) and np.all(hi - lo > 0)
    truth = ll.curve({"beta": 0.4}, n=60)["series"]["cases"]
    w = hi - lo
    assert np.all(truth >= lo - 0.05 * w) and np.all(truth <= hi + 0.05 * w)
    assert (hi - lo).max() < 0.2 * hi.max()                                          # narrow: 12 large counts pin beta down
    assert "not a prediction interval" in rs.bands(n=10)["kind"]


def test_r0_over_the_sets_matches_the_engine_and_the_formula(sir):
    ll, fit, rs = sir
    fn = RG.r0_function(ll.model)
    assert fn({}) == pytest.approx(report.analyse(ll.model)["R0num"], rel=1e-9)
    assert fn({"beta": 0.6}) == pytest.approx(3.0, rel=1e-9)                       # closed SIR: beta / gamma
    r0 = rs.r0(fn)
    assert r0["available"] and r0["lower"] <= r0["estimate"] <= r0["upper"] and r0["n_sets"] == 151
    betas = [s["theta"]["beta"] for s in rs.sets]
    assert r0["lower"] == pytest.approx(min(betas) / 0.2, rel=1e-6) and r0["upper"] == pytest.approx(max(betas) / 0.2, rel=1e-6)
    assert r0["fraction_above_one"] == 1.0 and "inner estimate" in r0["note"]


def test_r0_is_unavailable_when_no_flow_is_an_infection():
    m = T.sir_model()
    for f in m.flows:
        f.infection = False
    assert RG.r0_function(m) is None


def test_the_result_is_plain_data(sir):
    _, _, rs = sir
    d = rs.to_dict()
    json.dumps(d)
    assert d["n_sets"] == 150 and "hit-and-run" in d["description"] and d["bands"]["n_sets"] == 150 and d["r0"]["available"]
    assert d["spread"]["beta"]["min"] <= d["spread"]["beta"]["median"] <= d["spread"]["beta"]["max"]


def test_curve_follows_the_anchor_for_a_series_that_ends_at_its_date():
    spec = dict(series=[dict(name="cases", anchor="end", noise="poisson", reporting_fraction=0.4)])
    ll = T.FO.Likelihood(T.sir_model(), T.DATA, spec)
    c = ll.curve({"beta": 0.5}, n=12)["series"]["cases"]
    p = ll.predict({"beta": 0.5})["cases"]
    assert c[1:] == pytest.approx(p[1:], rel=1e-6)                                  # row 0 is left out of the fit: its period starts before time zero
    start = T.FO.Likelihood(T.sir_model(), T.DATA, dict(series=[dict(name="cases", anchor="start", noise="poisson", reporting_fraction=0.4)]))
    assert not c[1:] == pytest.approx(start.curve({"beta": 0.5}, n=12)["series"]["cases"][1:], rel=1e-3)


def test_a_region_far_smaller_than_its_box_is_still_sampled_out_to_its_edges():
    f = lambda t: -0.5 * ((math.log(t["k"]) - math.log(2.0)) / 0.002) ** 2
    frees = [OPT.Free("k", "parameter", 0.05, 3.0, 1.0, "log")]
    r = RG.sample_region(T.stand_in(f, frees, dict(k=2.0), 0.0), n_sets=300)
    ks = np.array([s["theta"]["k"] for s in r.sets])
    half = float(np.sqrt(2 * r.drop)) * 0.002
    lo, hi = 2.0 * math.exp(-half), 2.0 * math.exp(half)
    assert ks.min() >= lo - 1e-9 and ks.max() <= hi + 1e-9
    assert (ks.max() - ks.min()) > 0.985 * (hi - lo)                                # a coarse bisection stopped 2 to 3 % short of each edge


# ---------------------------------------------------------------------------------------------- the predictive band
def test_noise_draws_follow_the_noise_model():
    rng = np.random.default_rng(3)
    mu = np.array([5.0, 50.0, 400.0])
    p = RG.draw_noise(rng, "poisson", mu, 20000)
    assert p.mean(axis=0) == pytest.approx(mu, rel=0.03) and p.var(axis=0) == pytest.approx(mu, rel=0.06)
    nb = RG.draw_noise(rng, "negbin", mu, 40000, dispersion=0.3)
    assert nb.mean(axis=0) == pytest.approx(mu, rel=0.03) and nb.var(axis=0) == pytest.approx(mu + 0.3 * mu ** 2, rel=0.08)
    assert RG.draw_noise(rng, "negbin", mu, 20000, dispersion=0.0).var(axis=0) == pytest.approx(mu, rel=0.06)       # Poisson limit
    g = RG.draw_noise(rng, "gaussian", mu, 20000, sigma=3.0)
    assert g.mean(axis=0) == pytest.approx(mu, rel=0.02) and g.std(axis=0) == pytest.approx(3.0, rel=0.05)
    sq = RG.draw_noise(rng, "gaussian", mu, 20000, sigma=0.5, scale="sqrt")
    assert np.all(sq >= 0) and np.sqrt(sq).mean(axis=0) == pytest.approx(np.sqrt(mu), rel=0.02)
    lg = RG.draw_noise(rng, "gaussian", mu, 20000, sigma=0.2, scale="log1p")
    assert np.all(lg >= 0) and np.log1p(lg).mean(axis=0) == pytest.approx(np.log1p(mu), rel=0.02)
    assert RG.draw_noise(rng, "poisson", np.array([0.0]), 50).max() == 0
    with pytest.raises(ValueError):
        RG.draw_noise(rng, "weibull", mu, 5)


def test_the_predictive_band_is_wider_than_the_band_and_holds_most_of_the_data(sir):
    ll, fit, rs = sir
    b = rs.bands(n=len(ll.t))
    s = b["series"]["cases"]
    lo, hi, plo, phi = (np.array(s[k]) for k in ("lower", "upper", "predictive_lower", "predictive_upper"))
    assert np.all(plo <= lo + 1e-9) and np.all(phi >= hi - 1e-9) and np.all(phi - plo > hi - lo)
    y = np.asarray(ll._series[0]["y"], dtype=float)[ll._series[0]["active"]]
    inside = (y >= plo[ll._series[0]["active"]]) & (y <= phi[ll._series[0]["active"]])
    assert inside.mean() >= 0.8                                                      # a 95 % band around the data it was fitted to
    assert b["predictive"]["level"] == rs.level and b["predictive"]["n_draws"] == 20 * (rs.n_sets + 1)
    assert "not a prediction interval with guaranteed coverage" in b["predictive"]["kind"]


def test_the_predictive_band_is_repeatable_and_can_be_left_out(sir):
    ll, fit, rs = sir
    a, b = rs.bands(n=20)["series"]["cases"], rs.bands(n=20)["series"]["cases"]
    assert a["predictive_lower"] == b["predictive_lower"] and a["predictive_upper"] == b["predictive_upper"]
    off = rs.bands(n=20, predictive=False)
    assert "predictive" not in off and "predictive_lower" not in off["series"]["cases"]
    other = rs.prediction_bands(n=20, seed=99)[0]["cases"]
    assert other["lower"] != a["predictive_lower"]
