"""T18 SIDARTHE: Giordano, Blanchini, Bruno, Colaneri, Di Filippo, Di Matteo & Colaneri, Nature Medicine 26(6):855-860 (2020).

Open access. The equations were read through automatic text extraction (garbled) and reconstructed:
  S' = -S(aI + bD + gA + dR),  I' = S(aI + bD + gA + dR) - (eps + zeta + lam) I,  D' = eps I - (eta + rho) D,  A' = zeta I - (theta + mu + kappa) A,
  R' = eta D + theta A - (nu + xi) R,  T' = mu A + nu R - (sigma + tau) T,  H' = lam I + rho D + kappa A + xi R + sigma T,  E' = tau T.
They are confirmed here by mass conservation and by the paper's own printed R0 values for six parameter sets (days 1, 4, 12, 22, 28, 38).
R0 (eq. 18) = a/r1 + b eps/(r1 r2) + g zeta/(r1 r3) + d eta eps/(r1 r2 r4) + d zeta theta/(r1 r3 r4), r1 = eps + zeta + lam, r2 = eta + rho,
r3 = theta + mu + kappa, r4 = nu + xi. Proposition 1: the infection-free states are asymptotically stable iff S-bar < S* = 1/R0; Proposition 2: the limit of S
cannot exceed S*.
"""
import numpy as np
import pytest
import sympy as sp
import epimodelstudio as E
from epimodelstudio import analysis as A

NAME = "sidarthe"
BASE = dict(alpha=0.570, beta=0.011, gamma=0.456, delta=0.011, epsilon=0.171, theta=0.371, zeta=0.125, eta=0.125, mu=0.017, nu=0.027,
            tau=0.01, lam=0.034, rho=0.034, kappa=0.017, xi=0.017, sigma=0.017)
PHASES = [  # (day, changes from the previous phase, printed R0)
    (1, {}, 2.38),
    (4, dict(alpha=0.422, beta=0.0057, delta=0.0057, gamma=0.285), 1.66),
    (12, dict(epsilon=0.143), 1.80),
    (22, dict(alpha=0.360, beta=0.005, delta=0.005, gamma=0.200, zeta=0.034, eta=0.034, mu=0.008, nu=0.015, lam=0.08, rho=0.017, kappa=0.017,
              xi=0.017, sigma=0.017), 1.60),
    (28, dict(alpha=0.210, gamma=0.110), 0.99),
    (38, dict(epsilon=0.200, rho=0.020, kappa=0.020, xi=0.020, sigma=0.010, zeta=0.025, eta=0.025), 0.85),
]


@pytest.fixture(autouse=True)
def generous_time_budgets(monkeypatch):
    from epimodelstudio import settings as ST
    monkeypatch.setitem(ST.TIMEOUTS, "r0_eigenvalues_s", 300)
    monkeypatch.setitem(ST.TIMEOUTS, "hurwitz_symbolic_s", 300)


def paper_R0(P):
    r1, r2, r3, r4 = P["epsilon"] + P["zeta"] + P["lam"], P["eta"] + P["rho"], P["theta"] + P["mu"] + P["kappa"], P["nu"] + P["xi"]
    return (P["alpha"] / r1 + P["beta"] * P["epsilon"] / (r1 * r2) + P["gamma"] * P["zeta"] / (r1 * r3)
            + P["delta"] * P["eta"] * P["epsilon"] / (r1 * r2 * r4) + P["delta"] * P["zeta"] * P["theta"] / (r1 * r3 * r4))


def paper_rhs(P, s):
    S, I, D, A_, R, T, H, E_ = s
    inf = S * (P["alpha"] * I + P["beta"] * D + P["gamma"] * A_ + P["delta"] * R)
    return np.array([-inf, inf - (P["epsilon"] + P["zeta"] + P["lam"]) * I, P["epsilon"] * I - (P["eta"] + P["rho"]) * D,
                     P["zeta"] * I - (P["theta"] + P["mu"] + P["kappa"]) * A_, P["eta"] * D + P["theta"] * A_ - (P["nu"] + P["xi"]) * R,
                     P["mu"] * A_ + P["nu"] * R - (P["sigma"] + P["tau"]) * T,
                     P["lam"] * I + P["rho"] * D + P["kappa"] * A_ + P["xi"] * R + P["sigma"] * T, P["tau"] * T])


def test_T18_defaults_are_the_day_1_set_and_the_initial_state_of_the_paper():
    m = E.TEMPLATES[NAME]()
    assert m.parameters == BASE and m.compartments == ["S", "I", "D", "A", "R", "T", "H", "E"] and m.infected == ["I", "D", "A", "R", "T"]
    assert m.init["I"] * 60e6 == pytest.approx(200) and m.init["D"] * 60e6 == pytest.approx(20) and m.init["A"] * 60e6 == pytest.approx(1)
    assert m.init["R"] * 60e6 == pytest.approx(2) and sum(m.init.values()) == pytest.approx(1.0, abs=1e-15)


def test_T18_vector_field_equals_the_reconstructed_equations_and_conserves_the_total():
    m = E.TEMPLATES[NAME](); names, f = A.lam_rhs(m)
    assert [str(n) for n in names] == list(m.compartments)
    rng = np.random.default_rng(3)
    for _ in range(6):
        s = rng.uniform(0.01, 1, 8); got = np.array(f(0, s), float)
        assert np.allclose(got, paper_rhs(m.parameters, s), rtol=1e-12, atol=1e-14) and abs(got.sum()) < 1e-14


@pytest.mark.parametrize("day,printed", [(d, r) for d, _, r in PHASES])
def test_T18_engine_R0_reproduces_every_printed_value(day, printed):
    P = dict(BASE)
    for d, ch, _ in PHASES:
        P.update(ch)
        if d == day:
            break
    m = E.TEMPLATES[NAME](**P)
    d_, free = A.dfe(m); ng = A.ngm(m, d_)
    R0 = float(A.to_num(m, ng["R0"]))
    # the engine reports the control number at the starting state, S(0) times eq. 18 (S(0) is 1 minus 223 per 60 million)
    assert R0 == pytest.approx(m.init["S"] * paper_R0(P), rel=1e-12)             # eq. 18 as printed (delta on both terms ending in R)
    assert abs(paper_R0(P) - printed) < 0.0051                                   # the paper's values are rounded to two decimals


def test_T18_eq18_equals_independent_next_generation_matrix():
    m = E.TEMPLATES[NAME](); P = m.parameters
    r1, r2, r3, r4 = P["epsilon"] + P["zeta"] + P["lam"], P["eta"] + P["rho"], P["theta"] + P["mu"] + P["kappa"], P["nu"] + P["xi"]
    F = np.zeros((4, 4)); F[0] = [P["alpha"], P["beta"], P["gamma"], P["delta"]]           # new infections enter I; order I, D, A, R
    V = np.array([[r1, 0, 0, 0], [-P["epsilon"], r2, 0, 0], [-P["zeta"], 0, r3, 0], [0, -P["eta"], -P["theta"], r4]])
    assert max(abs(np.linalg.eigvals(F @ np.linalg.inv(V)))) == pytest.approx(paper_R0(P), rel=1e-12)
    # dropping delta from the last term would change the number: the printed formula is the right one
    wrong = paper_R0(P) - P["delta"] * P["zeta"] * P["theta"] / (r1 * r3 * r4) + P["zeta"] * P["theta"] / (r1 * r3 * r4)
    assert abs(wrong - paper_R0(P)) > 0.01


@pytest.mark.parametrize("Sbar", [0.2, 0.4, 0.45, 0.8, 1.0])
def test_T18_proposition_1_infection_free_state_stable_iff_Sbar_below_threshold(Sbar):
    m = E.TEMPLATES[NAME](); P = m.parameters
    Sstar = 1.0 / paper_R0(P)
    point = [Sbar, 0, 0, 0, 0, 0, 1.0 - Sbar, 0.0]
    ev = np.linalg.eigvals(A.jac_num(m, point))
    top = ev.real[np.abs(ev.real) > 1e-9].max()                      # the three zero eigenvalues belong to the continuum of equilibria
    assert (top < 0) == (Sbar < Sstar)


def test_T18_proposition_2_final_susceptible_fraction_is_below_threshold():
    m = E.TEMPLATES[NAME](); P = m.parameters
    t, Y = A.simulate(m, t_end=1500, n=300)
    assert Y[0, -1] < 1.0 / paper_R0(P) and Y[1:6, -1].sum() < 1e-6 and abs(Y[:, -1].sum() - 1) < 1e-8


@pytest.mark.parametrize("name", ["sidarthe", "sir_closed"])
def test_T18_long_run_state_of_a_closed_model_keeps_the_total(name):
    """Regression: the root-finder polish used to wander along the continuum of equilibria (sidarthe came out as a state with total 32)."""
    m = E.TEMPLATES[name](); y, res = A.numeric_endemic(m)
    assert abs(float(np.sum(y)) - sum(m.init.values())) < 1e-8 and res < 1e-6


def test_T18_report_labels_continuum_and_runs_fast(tmp_path):
    import json, time
    from epimodelstudio import report as R
    m = E.TEMPLATES[NAME]()
    t0 = time.time(); R.run(m, str(tmp_path)); took = time.time() - t0
    text = open(tmp_path / "report.md", encoding="utf-8").read()
    assert "continuum" in text and "NOT DECIDED" in text and "Automatic cross-checks: 12 of 12 passed" in text
    assert took < 300
