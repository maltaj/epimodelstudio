"""T17 HIV transmission and AIDS: Anderson, Medley, May & Johnson, IMA J. Math. Appl. Med. Biol. 3 (1986) 229-263, Section 4.2.

The original was read on 18 Nov 2026: equations (4.9a-d), X susceptible, Y infected and infectious, A AIDS cases, Z seropositive non-AIDS (the
paper's letters; the tool names them S, I, A, P); N = S + I + P + A:
  dX/dt = B - mu X - lam c X,  dY/dt = lam c X - (v + mu) Y,  dA/dt = p v Y - (d + mu) A,  dZ/dt = (1 - p) v Y - mu Z.
The defaults are the paper's Fig. 10 values. Results checked here are independent derivations, the printed formulas for the model without
deaths (R0 = beta c D, growth rate beta c - v), and the printed shape of Fig. 10.
"""
import numpy as np
import pytest
import sympy as sp
from scipy.optimize import fsolve
import epimodelstudio as E
from epimodelstudio import analysis as A, advisor as AD, backward as BB

NAME = "hiv_anderson"


@pytest.fixture(autouse=True)
def generous_time_budgets(monkeypatch):
    from epimodelstudio import settings as ST
    monkeypatch.setitem(ST.TIMEOUTS, "r0_eigenvalues_s", 300)
    monkeypatch.setitem(ST.TIMEOUTS, "hurwitz_symbolic_s", 300)


def restated_rhs(P, s):
    S, I, A_, Pn = s
    N = S + I + A_ + Pn
    lam_c = P["beta"] * P["c"] * I / N
    return np.array([P["B"] - P["mu"] * S - lam_c * S, lam_c * S - (P["v"] + P["mu"]) * I,
                     P["p"] * P["v"] * I - (P["d"] + P["mu"]) * A_, (1 - P["p"]) * P["v"] * I - P["mu"] * Pn])


@pytest.mark.parametrize("kw", [dict(), dict(c=4.0), dict(p=0.2, d=0.5), dict(mu=0.05, B=400.0)])
def test_T17_vector_field_equals_the_restated_equations(kw):
    m = E.TEMPLATES[NAME](**kw); names, f = A.lam_rhs(m)
    assert [str(n) for n in names] == ["S", "I", "A", "P"]
    rng = np.random.default_rng(1)
    for _ in range(5):
        s = rng.uniform(1, 500, 4)
        assert np.allclose(f(0, s), restated_rhs(m.parameters, s), rtol=1e-12, atol=1e-12)


def test_T17_R0_DFE_and_growth_rate():
    m = E.TEMPLATES[NAME](); d, free = A.dfe(m); ng = A.ngm(m, d); P = m.parameters
    assert free == []
    assert A.to_num(m, ng["R0"]) == pytest.approx(P["beta"] * P["c"] / (P["mu"] + P["v"]), rel=1e-12)
    dd = {str(k): v for k, v in d.items()}
    assert sp.simplify(dd["S"] - sp.Symbol("B", positive=True) / sp.Symbol("mu", positive=True)) == 0 and dd["I"] == dd["A"] == dd["P"] == 0
    point = [P["B"] / P["mu"], 0, 0, 0]
    top = np.linalg.eigvals(A.jac_num(m, point)).real.max()
    assert top == pytest.approx(P["beta"] * P["c"] - P["mu"] - P["v"], rel=1e-9)          # May & Anderson (3.8): alpha = beta c - mu - v
    tiny = E.TEMPLATES[NAME](mu=1e-9, B=1e-5); d2, _ = A.dfe(tiny)
    assert A.to_num(tiny, A.ngm(tiny, d2)["R0"]) == pytest.approx(tiny.parameters["beta"] * tiny.parameters["c"] / tiny.parameters["v"], rel=1e-6)   # R0 -> beta c / v


@pytest.mark.parametrize("kw", [dict(), dict(c=3.0, p=0.7), dict(beta=0.2, d=0.4, v=0.15)])
def test_T17_endemic_state_matches_independent_derivation(kw):
    m = E.TEMPLATES[NAME](**kw); P = m.parameters
    R0 = P["beta"] * P["c"] / (P["mu"] + P["v"]); assert R0 > 1
    g = (1 + P["p"] * P["v"] / (P["d"] + P["mu"]) + (1 - P["p"]) * P["v"] / P["mu"]) / (P["v"] + P["mu"])
    S = P["B"] * g / (R0 - 1 + P["mu"] * g)                                  # from S/N = 1/R0 and the four balance equations
    I = (P["B"] - P["mu"] * S) / (P["v"] + P["mu"])
    star = np.array([S, I, P["p"] * P["v"] * I / (P["d"] + P["mu"]), (1 - P["p"]) * P["v"] * I / P["mu"]])
    assert np.abs(restated_rhs(P, star)).max() < 1e-9 * P["B"] and S / star.sum() == pytest.approx(1 / R0, rel=1e-12)
    names, f = A.lam_rhs(m)
    sol = fsolve(lambda v: f(0, v), star * 1.05)
    assert np.allclose(sol, star, rtol=1e-8)
    assert np.linalg.eigvals(A.jac_num(m, star)).real.max() < 0


def test_T17_no_endemic_state_below_threshold_and_forward_bifurcation():
    low = E.TEMPLATES[NAME](c=0.5); P = low.parameters
    assert P["beta"] * P["c"] / (P["mu"] + P["v"]) < 1
    point = [P["B"] / P["mu"], 0, 0, 0]
    assert np.linalg.eigvals(A.jac_num(low, point)).real.max() < 0
    m = E.TEMPLATES[NAME](); d, _ = A.dfe(m); ng = A.ngm(m, d)
    c = BB.coefficients(m, d, ng["R0"]); assert c["ok"] and not c["backward"]


def test_T17_total_population_balance_and_positivity_use_the_declared_fraction():
    m = E.TEMPLATES[NAME](); P = m.parameters
    s = np.array([700.0, 300.0, 50.0, 120.0]); N = s.sum()
    assert restated_rhs(P, s).sum() == pytest.approx(P["B"] - P["mu"] * N - P["d"] * s[2], rel=1e-12)
    w = A.well_posedness(m)
    assert w["status"] == A.DERIVED and "declared range of the fraction" in w["text"] and "not something the tool proves" in w["text"]
    # without the declaration the sign of 1 - p cannot be decided, and the label says so
    bare = E.TEMPLATES[NAME](); bare.declare(param_info={k: {kk: vv for kk, vv in i.items() if kk not in ("min", "max")} for k, i in bare.param_info.items()})
    assert A.well_posedness(bare)["status"] == A.NODEC
    # a fraction above 1 would drive P negative; the model is refused at validation, whatever the declaration says
    with pytest.raises(Exception, match="driven negative"):
        E.TEMPLATES[NAME](p=1.5)


def test_T17_outcome_measures_count_everyone_living_with_hiv_and_advisor_finds_it():
    m = E.TEMPLATES[NAME](); assert m.infected == ["I", "A", "P"]
    got = AD.recommend(dict(pathway="direct", latent="none", immunity="none", population="open", vaccine="no", features=["disease_death"]))
    names = [s["name"] for s in got["suggestions"]] if isinstance(got, dict) and "suggestions" in got else [s["name"] for s in got]
    assert NAME in names


def test_T17_default_reproduces_the_shape_of_the_papers_fig_10():
    """Fig. 10 (R0 = 5.15, D = 5 yr, p = 0.3, d = 1, mu = 1/32, N(0) = 100,000, recruitment 1333.3): the seropositive fraction
    (A + I + P)/N peaks near 0.95 and AIDS incidence peaks 13 to 15 years after introduction."""
    from scipy.integrate import solve_ivp
    m = E.TEMPLATES[NAME](); P = m.parameters
    assert P["beta"] * P["c"] / (P["mu"] + P["v"]) == pytest.approx(5.15, abs=0.01)
    assert 1 / P["v"] == pytest.approx(5.0) and P["p"] == 0.3 and P["d"] == 1.0 and P["mu"] == pytest.approx(1 / 32) and P["B"] == pytest.approx(1333.3)
    s = solve_ivp(lambda t, y: restated_rhs(P, y), [0, 30], [m.init["S"], m.init["I"], 0.0, 0.0], t_eval=np.arange(0, 30.01, 0.1), rtol=1e-9, atol=1e-9, method="LSODA")
    S, I, A_, Pn = s.y; N = S + I + A_ + Pn
    sero = (A_ + I + Pn) / N
    assert sero.max() == pytest.approx(0.95, abs=0.015)
    assert 13 <= s.t[np.argmax(P["p"] * P["v"] * I / N)] <= 15
