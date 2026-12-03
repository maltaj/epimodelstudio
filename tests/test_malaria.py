"""Malaria library models checked against their sources (T11-T14).

T11 SIRS humans / SI mosquitoes. Source: Tilahun, "Backward bifurcation in SIRS malaria model", arXiv:1707.00924.
    Paper: R0 = sqrt( beta_h beta_v Lambda_v alpha_h / (Lambda_h alpha_v^2 (gamma_h + rho_h + alpha_h)) ); backward bifurcation occurs,
    and lowering the disease death rate rho_h enough removes it. (The paper's own numerical values were not available; the template's are illustrative.)
T12 Partial immunity to reinfection. Source: "Mathematical Analysis of a Malaria Model with Partial Immunity to Reinfection",
    Abstract and Applied Analysis 2013, 405258. Standard incidence, system (1): printed R0 = b^2 m beta_h beta_v / (mu_v alpha_1) with
    m = (Lambda_v/mu_v)/(Lambda_h/mu_h), alpha_1 = gamma_h + mu_h + delta_h (a two-generation number: the engine's one-generation R0 is its square root);
    backward bifurcation iff sigma > (mu_v(gamma_h+mu_h) + b mu_h beta_v - mu_v delta_h)/(gamma_h mu_v).
T13 Same paper, mass-action system (25): printed R_mass = b^2 Lambda_h Lambda_v beta_h beta_v / ((mu_h+gamma_h+delta_h) mu_h mu_v^2); no backward
    bifurcation; DFE globally stable for R_mass <= 1; Figures 5 and 6 report R_mass = 0.0789 and 9.1843 (reproduced below).
T14 Malaria SEIRS-SEI. Source: N. Chitnis, PhD thesis (Univ. of Arizona, 2005), eq. (2.1), Table 2.3 (family of Chitnis, Cushing & Hyman, SIAM J. Appl.
    Math. 67 (2006)): bifurcation at R0 = 1 is backward for delta_h = 3.45392e-4 and forward for delta_h = 3.41938e-5.
    DISCREPANCY: the thesis prints R0 = 0.9690 for Table 2.3, and the sigma_vh where R0 = 1 as 0.5779 (and 0.5559 for the smaller delta_h). Working the
    next-generation quantities out by hand from the thesis's own definitions gives 0.958 (sigma_vh = 0.5845 and 0.5623), which is what the engine gives. All
    printed values are about 1.1% off in the same direction, so the printed ones look like a rounding/parameter slip in the source. The qualitative
    conclusions (backward vs forward) agree with the thesis.
"""
import numpy as np
import sympy as sp
import pytest
import epimodelstudio as E
from epimodelstudio import analysis as A, backward as B


@pytest.fixture(autouse=True)
def generous_time_budgets(monkeypatch):
    """The engine caps symbolic work by wall-clock time (a slow or busy machine then falls back to numbers and says so). These tests check
    the mathematics, not the speed, so they give the symbolic steps room even when many tests run at once."""
    from epimodelstudio import settings as ST
    monkeypatch.setitem(ST.TIMEOUTS, "r0_eigenvalues_s", 300)
    monkeypatch.setitem(ST.TIMEOUTS, "hurwitz_symbolic_s", 300)


def S_(n): return sp.Symbol(n, positive=True)


def setup(name, **kw):
    m = E.TEMPLATES[name](**kw); d, free = A.dfe(m); ng = A.ngm(m, d)
    return m, d, free, ng


# ------------------------------------------------------------------ T11
def test_T11_tilahun_R0_and_DFE_match_paper():
    m, d, free, ng = setup("malaria_sirs_tilahun")
    assert free == []
    Lh, Lv, ah, av, bh, bv, gh, rh = [S_(x) for x in "Lambda_h Lambda_v alpha_h alpha_v beta_h beta_v gamma_h rho_h".split()]
    paper = sp.sqrt(bh * bv * Lv * ah / (Lh * av**2 * (gh + rh + ah)))
    assert sp.simplify(ng["R0"] ** 2 - paper ** 2) == 0
    dd = {str(k): sp.simplify(v) for k, v in d.items()}
    assert sp.simplify(dd["Sh"] - Lh / ah) == 0 and sp.simplify(dd["Sv"] - Lv / av) == 0 and dd["Ih"] == 0 and dd["Iv"] == 0 and dd["Rh"] == 0


def test_T11_tilahun_backward_bifurcation_needs_enough_disease_death():
    res = []
    for rho in (0.0, 0.001, 0.01, 0.1, 0.5):
        m, d, _, ng = setup("malaria_sirs_tilahun", rho_h=rho)
        c = B.coefficients(m, d, ng["R0"]); assert c["ok"] and c["assumptions_ok"]
        res.append(c["backward"])
    assert res == [False, False, False, True, True]          # paper: backward bifurcation for large rho_h, removed below a threshold


def test_T11_tilahun_endemic_state_exists_below_one_when_backward():
    m, d, _, ng = setup("malaria_sirs_tilahun", rho_h=0.5)
    c = B.coefficients(m, d, ng["R0"])
    sc = E.TEMPLATES["malaria_sirs_tilahun"](rho_h=0.5, beta_h=c["crit"] * 0.97)          # R0 just below 1
    eq = B.equilibria(sc)
    assert A.to_num(sc, A.ngm(sc, A.dfe(sc)[0])["R0"]) < 1 and any(st for _, st in eq)


# ------------------------------------------------------------------ T12
def test_T12_partial_immunity_R0_is_sqrt_of_papers_number_and_DFE_matches():
    m, d, free, ng = setup("malaria_partial_immunity")
    assert free == []
    Lh, Lv, mh, mv, gh, dh, b, bh, bv = [S_(x) for x in "Lambda_h Lambda_v mu_h mu_v gamma_h delta_h b beta_h beta_v".split()]
    mm = (Lv / mv) / (Lh / mh); a1 = gh + mh + dh
    paper = b**2 * mm * bh * bv / (mv * a1)
    assert sp.simplify(ng["R0"] ** 2 - paper) == 0
    dd = {str(k): sp.simplify(v) for k, v in d.items()}
    assert sp.simplify(dd["Sh"] - Lh / mh) == 0 and sp.simplify(dd["Sv"] - Lv / mv) == 0


def _paper_sigma_threshold(P):
    return (P["mu_v"] * (P["gamma_h"] + P["mu_h"]) + P["b"] * P["mu_h"] * P["beta_v"] - P["mu_v"] * P["delta_h"]) / (P["gamma_h"] * P["mu_v"])


def test_T12_backward_bifurcation_sign_agrees_with_papers_sigma_condition():
    rng = np.random.default_rng(11); nb = nf = 0; checked = 0
    while (nb < 6 or nf < 6) and checked < 400:
        checked += 1
        P = dict(Lambda_h=rng.uniform(1, 50), Lambda_v=rng.uniform(1, 500), mu_h=10 ** rng.uniform(-4.5, -1.5), mu_v=10 ** rng.uniform(-2, -0.7),
                 gamma_h=10 ** rng.uniform(-3.5, -1), delta_h=10 ** rng.uniform(-4, -1.5), b=rng.uniform(0.2, 0.8), beta_v=rng.uniform(0.05, 0.9))
        thr = _paper_sigma_threshold(P)
        if not (0.05 < thr < 0.95): continue
        sigma = min(0.99, thr + 0.2) if nb < 6 and (nb <= nf) else max(0.01, thr - 0.2)
        want = sigma > thr
        if (want and nb >= 6) or (not want and nf >= 6): continue
        P["sigma"] = sigma; P["beta_h"] = 0.3
        m = E.TEMPLATES["malaria_partial_immunity"](**P); d, _ = A.dfe(m); ng = A.ngm(m, d)
        c = B.coefficients(m, d, ng["R0"], name="beta_h")
        assert c["ok"], c
        assert c["backward"] == want, (P, thr, c["a"])
        nb += want; nf += (not want)
    assert nb >= 6 and nf >= 6


def test_T12_figure1_parameters_give_backward_bifurcation_and_an_endemic_state_below_one():
    m, d, _, ng = setup("malaria_partial_immunity")                       # paper's Figure 1 values (+ our beta_h, sigma)
    R0 = A.to_num(m, ng["R0"]); assert R0 < 1
    assert _paper_sigma_threshold(m.parameters) < 0                      # so every sigma > 0 is above the paper's threshold
    c = B.coefficients(m, d, ng["R0"], name="beta_h"); assert c["ok"] and c["backward"]
    eq = B.equilibria(m); assert any(st for _, st in eq)             # an endemic state although R0 < 1


# ------------------------------------------------------------------ T13
def test_T13_mass_action_R_matches_paper_and_figures_5_and_6():
    m, d, free, ng = setup("malaria_partial_immunity_mass_action")
    assert free == []
    Lh, Lv, mh, mv, gh, dh, b, bh, bv = [S_(x) for x in "Lambda_h Lambda_v mu_h mu_v gamma_h delta_h b beta_h beta_v".split()]
    Rmass = b**2 * Lh * Lv * bh * bv / ((mh + gh + dh) * mh * mv**2)
    assert sp.simplify(ng["R0"] ** 2 - Rmass) == 0
    f6 = dict(m.parameters)
    assert abs(float(sp.N(Rmass.subs({S_(k): v for k, v in f6.items()}))) - 9.1843) < 5e-4          # Figure 6
    f5 = dict(f6, mu_h=0.5, mu_v=0.06)
    assert abs(float(sp.N(Rmass.subs({S_(k): v for k, v in f5.items()}))) - 0.0789) < 5e-4          # Figure 5
    for swap in (False, True):                                                                      # the paper does not say which beta is which
        kw = dict(beta_h=1e-5, beta_v=5e-3) if swap else dict(beta_h=5e-3, beta_v=1e-5)
        assert abs(A.to_num(E.TEMPLATES["malaria_partial_immunity_mass_action"](**kw), ng["R0"]) ** 2 - 9.1843) < 5e-3


def test_T13_mass_action_has_no_backward_bifurcation():
    m, d, _, ng = setup("malaria_partial_immunity_mass_action")
    c = B.coefficients(m, d, ng["R0"], name="beta_h"); assert c["ok"] and not c["backward"]


def test_T13_mass_action_figure5_dies_out_figure6_goes_endemic():
    for kw, endemic in ((dict(mu_h=0.5, mu_v=0.06), False), (dict(), True)):
        m = E.TEMPLATES["malaria_partial_immunity_mass_action"](**kw)
        _, y = A.simulate(m, t_end=6000)
        ih, iv = y[1, -1], y[4, -1]
        assert (ih > 1e-3) == endemic and (iv > 1e-3) == endemic, (kw, ih, iv)


def test_T13_endemic_state_matches_papers_quadratic():
    m = E.TEMPLATES["malaria_partial_immunity_mass_action"]()
    P = m.parameters; Lh, Lv, mh, mv, gh, dh, b, bh, bv, sg = [P[k] for k in "Lambda_h Lambda_v mu_h mu_v gamma_h delta_h b beta_h beta_v sigma".split()]
    d1 = b**2 * bv**2 * (mh + dh) * (sg * b * Lv * bh + mh * mv) * (b * Lv * bh + mh * mv) + gh * b**2 * bv**2 * mh * mv * (b * Lv * bh + mh * mv)
    d2 = (b * bv * mh * mv**2 * (mh + gh + dh) * (b * Lv * bh + mh * mv) + b * bv * mh * mv**2 * (mh + dh) * (sg * b * Lv * bh + mh * mv)
          + gh * b * bv * mh**2 * mv**3 - b**3 * Lv * Lh * bh * bv**2 * (b * sg * Lv * bh + mv * mh))
    d3 = (mh + gh + dh) * mh**2 * mv**4 * (1 - b**2 * Lh * Lv * bh * bv / ((mh + gh + dh) * mh * mv**2))
    roots = [r.real for r in np.roots([d1, d2, d3]) if abs(r.imag) < 1e-12 and r.real > 0]
    assert len(roots) == 1
    Ih = roots[0]
    _, y = A.simulate(m, t_end=20000)
    assert abs(y[1, -1] - Ih) / Ih < 1e-3                                 # simulation settles on the paper's Ih*
    Sv = Lv / (bv * b * Ih + mv); Iv = b * Lv * bv * Ih / (mv * (b * bv * Ih + mv))
    assert abs(y[3, -1] - Sv) / Sv < 1e-3 and abs(y[4, -1] - Iv) / Iv < 1e-3


# ------------------------------------------------------------------ T14
def _chitnis_hand_R0(sigma_vh, **kw):
    """R0 from the thesis's own definitions (K_hv * K_vh, then square root), written out independently of the engine."""
    P = E.TEMPLATES["malaria_chitnis"](sigma_vh=sigma_vh, **kw).parameters
    Nh = max(np.roots([P["mu2_h"], P["mu1_h"] - P["psi_h"], -P["Lambda_h"]]).real)
    Nv = (P["psi_v"] - P["mu1_v"]) / P["mu2_v"]
    fh = P["mu1_h"] + P["mu2_h"] * Nh; fv = P["mu1_v"] + P["mu2_v"] * Nv
    Khv = P["nu_v"] / (P["nu_v"] + fv) * sigma_vh * P["beta_hv"] / fv
    out_i = P["gamma_h"] + P["delta_h"] + fh
    per_human = (P["nu_h"] / (P["nu_h"] + fh)) * (P["beta_vh"] / out_i + P["gamma_h"] / out_i * P["beta_vh_r"] / (P["rho_h"] + fh))
    Kvh = sigma_vh * Nv / Nh * per_human
    return float(np.sqrt(Khv * Kvh)), Nh, Nv


def test_T14_chitnis_R0_matches_hand_calculation_and_differs_from_printed_value():
    m, d, free, ng = setup("malaria_chitnis")
    assert free == []
    R_hand, Nh, Nv = _chitnis_hand_R0(0.56)
    R_eng = A.to_num(m, ng["R0"])
    assert abs(R_eng - R_hand) / R_hand < 1e-6
    assert abs(R_eng - 0.9690) / 0.9690 > 0.005          # the printed 0.9690 is NOT reproduced (about 1.1% higher): documented discrepancy
    dd = {str(k): float(sp.N(sp.sympify(v).subs({S_(k2): v2 for k2, v2 in m.parameters.items()}))) for k, v in d.items()}
    assert abs(dd["Sh"] - Nh) < 1e-6 * Nh and abs(dd["Sv"] - Nv) < 1e-6 * Nv      # population sizes at the disease-free state


@pytest.mark.parametrize("delta_h,backward", [(3.45392e-4, True), (3.41938e-5, False)])
def test_T14_chitnis_bifurcation_direction_matches_thesis(delta_h, backward):
    m, d, _, ng = setup("malaria_chitnis", delta_h=delta_h)
    c = B.coefficients(m, d, ng["R0"], name="sigma_vh")
    assert c["ok"] and c["assumptions_ok"] and c["backward"] == backward
    assert abs(c["crit"] - _chitnis_critical_sigma(delta_h)) < 1e-6          # R0 = 1 exactly where the hand formula says (R0 is linear in sigma_vh)


def _chitnis_critical_sigma(delta_h):
    R, _, _ = _chitnis_hand_R0(1.0, delta_h=delta_h)
    return 1.0 / R


def test_T14_chitnis_stable_endemic_state_coexists_with_stable_disease_free_state_below_one():
    m = E.TEMPLATES["malaria_chitnis"](sigma_vh=0.56)
    assert A.to_num(m, A.ngm(m, A.dfe(m)[0])["R0"]) < 1
    eq = B.equilibria(m)
    stable = [y for y, st in eq if st]
    assert stable, "thesis: a stable endemic equilibrium exists at R0 just below 1 (hysteresis)"
