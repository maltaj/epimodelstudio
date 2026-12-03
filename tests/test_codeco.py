"""T16 Cholera with an aquatic reservoir: Codeco, BMC Infectious Diseases 1 (2001) 1 (open access).

The printed equations (1a-1c, 5, 8) did not survive text extraction, so the model is reconstructed from the paper's text: constant human
population H; S and I (R = H - S - I not tracked); bacteria B in water; infection a S B/(K+B); susceptibles replenished at n(H - S);
recovery r; net bacterial growth nb - mb; each infected person adds e to B. What the paper PRINTS and the tests reproduce:
  * Table 2: critical susceptible numbers S_C = 13,200 (community 1: a = 0.5) and 6,600 (communities 2 and 3: a = 1), from H = 10,000,
    K = 1e6, r = 0.2, nb - mb = -0.33, e = 10: S_C = K r (mb - nb) / (a e)
  * cholera persists only when S0 > S_C (so community 1, with H < S_C, stays cholera-free); R0 = H / S_C
  * a permanent reservoir (mb = nb) makes R0 infinite; the endemic state needs mb > nb.
Since the reconstruction reproduces both printed S_C values exactly, the structure is very likely the paper's; the exact equations were not seen.
The endemic infected number below is our own derivation (the paper's formula was not printed in the extracted text).
"""
import numpy as np
import pytest
import sympy as sp
from scipy.optimize import fsolve
import epimodelstudio as E
from epimodelstudio import analysis as A, backward as B

NAME = "cholera_codeco"
COMMUNITIES = dict(c1=dict(a=0.5), c2=dict(a=1.0), c3=dict(a=1.0, n=0.001))      # Table 2


@pytest.fixture(autouse=True)
def generous_time_budgets(monkeypatch):
    from epimodelstudio import settings as ST
    monkeypatch.setitem(ST.TIMEOUTS, "r0_eigenvalues_s", 300)
    monkeypatch.setitem(ST.TIMEOUTS, "hurwitz_symbolic_s", 300)


def S_C(m):
    P = m.parameters
    return P["K"] * P["r"] * (P["mb"] - P["nb"]) / (P["a"] * P["e"])


def R0(m):
    d, _ = A.dfe(m); return A.to_num(m, A.ngm(m, d)["R0"])


def test_T16_critical_susceptible_numbers_match_the_papers_table_2():
    assert S_C(E.TEMPLATES[NAME](**COMMUNITIES["c1"])) == pytest.approx(13200.0)
    assert S_C(E.TEMPLATES[NAME](**COMMUNITIES["c2"])) == pytest.approx(6600.0)
    assert S_C(E.TEMPLATES[NAME](**COMMUNITIES["c3"])) == pytest.approx(6600.0)


@pytest.mark.parametrize("c", ["c1", "c2", "c3"])
def test_T16_R0_equals_H_over_critical_susceptibles_and_DFE_matches(c):
    m = E.TEMPLATES[NAME](**COMMUNITIES[c]); d, free = A.dfe(m); ng = A.ngm(m, d)
    assert free == []
    assert {str(k): v for k, v in d.items()} == {"S": sp.Symbol("H", positive=True), "I": 0, "B": 0}
    assert R0(m) == pytest.approx(m.parameters["H"] / S_C(m), rel=1e-12)
    assert (R0(m) < 1) == (c == "c1")                        # community 1 is the cholera-free one; 2 and 3 can sustain cholera


def test_T16_R0_has_the_papers_closed_form_and_diverges_for_a_permanent_reservoir():
    m = E.TEMPLATES[NAME](); d, _ = A.dfe(m)
    H, a, e, K, r, mb, nb = [sp.Symbol(x, positive=True) for x in "H a e K r mb nb".split()]
    assert sp.simplify(A.ngm(m, d)["R0"] - H * a * e / (K * r * (mb - nb))) == 0
    vals = [R0(E.TEMPLATES[NAME](nb=0.43 - dm, mb=0.43 + 0.0)) for dm in (0.1, 0.01, 0.001)]      # mb - nb = 0.1, 0.01, 0.001
    assert vals[0] < vals[1] < vals[2] and vals[2] > 100 * vals[0] / 10 * 0.9           # grows like 1/(mb - nb)


def endemic_state(m, guess):
    names, f = A.lam_rhs(m)
    sol, info, ier, _ = fsolve(lambda v: f(0, v), guess, full_output=True, xtol=1e-13)
    assert ier == 1 and np.abs(f(0, sol)).max() < 1e-9
    return dict(zip([str(n) for n in names], sol))


@pytest.mark.parametrize("c", ["c2", "c3"])
def test_T16_endemic_state_formulas_and_stability(c):
    m = E.TEMPLATES[NAME](**COMMUNITIES[c]); P = m.parameters
    SC = S_C(m)
    Istar = P["n"] * (P["H"] - SC) / (P["r"] * (1 + P["n"] / P["a"]))               # our derivation: S* = S_C + r I*/a and n(H - S*) = r I*
    st = endemic_state(m, [SC, Istar, P["e"] * Istar / (P["mb"] - P["nb"])])
    assert st["I"] == pytest.approx(Istar, rel=1e-6) and st["S"] == pytest.approx(SC + P["r"] * Istar / P["a"], rel=1e-6)
    assert st["B"] == pytest.approx(P["e"] * st["I"] / (P["mb"] - P["nb"]), rel=1e-6)    # B = e I / (mb - nb) at equilibrium
    assert 0 < st["I"] < P["H"] - SC
    names = [str(n) for n in A.lam_rhs(m)[0]]
    assert np.linalg.eigvals(A.jac_num(m, [st[n] for n in names])).real.max() < 0   # stable, as the paper states for mb > nb


def test_T16_no_endemic_state_below_the_threshold_and_dfe_stable():
    m = E.TEMPLATES[NAME](**COMMUNITIES["c1"]); P = m.parameters
    assert R0(m) < 1
    J = A.jac_num(m, [P["H"], 0.0, 0.0])
    assert np.linalg.eigvals(J).real.max() < 0
    hi = E.TEMPLATES[NAME](**COMMUNITIES["c2"])
    assert np.linalg.eigvals(A.jac_num(hi, [hi.parameters["H"], 0.0, 0.0])).real.max() > 0


def test_T16_no_backward_bifurcation():
    m = E.TEMPLATES[NAME](); d, _ = A.dfe(m); c = B.coefficients(m, d, A.ngm(m, d)["R0"])
    assert c["ok"] and not c["backward"]
