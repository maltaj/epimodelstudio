"""T4: SIS with imperfect vaccination (Arino, Cooke, van den Driessche & Velasco-Hernandez 2004, eq. 8; after Kribs-Zaleta & Velasco-Hernandez 2000).
   T5: TB with exogenous reinfection (Wangari & Stone, PLoS ONE 2018, Eq. 1, 3, 13)."""
import numpy as np, sympy as sp, pytest
from scipy.optimize import brentq
import epimodelstudio as E
from epimodelstudio import analysis as A, backward as B


# ---------------------------------------------------------------- T4
@pytest.fixture(scope="module")
def sisv():
    m = E.TEMPLATES["sis_vaccination"](); d, _ = A.dfe(m); return d, A.ngm(m, d)["R0"]


def test_T4_Rvac_matches_paper(sisv):
    d, R0 = sisv
    b, g, dd, phi, s, th, al = [sp.Symbol(x, positive=True) for x in "beta gamma d phi sigma theta alpha".split()]
    Rvac = b / (dd + g) * (1 - (1 - s) * (phi + al * dd) / (dd + th + phi))
    assert sp.simplify(R0 - Rvac) == 0


def _paper_B(P, bs):      # B = sigma(beta-(d+gamma)) - (d+theta+sigma*phi); backward needs B>0 at R_vac=1 (paper, quadratic A I^2+B I+C)
    return P["sigma"] * (bs - (P["d"] + P["gamma"])) - (P["d"] + P["theta"] + P["sigma"] * P["phi"])


def _cases(n_each, seed=5):
    rng = np.random.default_rng(seed); out, nb, nf = [], 0, 0
    while nb < n_each or nf < n_each:
        P = dict(gamma=10 ** rng.uniform(-2, 1), d=10 ** rng.uniform(-3, -1), phi=10 ** rng.uniform(-2, 1),
                 sigma=rng.uniform(.01, .99), theta=10 ** rng.uniform(-3, 0), alpha=0.0, beta=2.0)
        den = 1 - (1 - P["sigma"]) * P["phi"] / (P["d"] + P["theta"] + P["phi"]); bs = (P["d"] + P["gamma"]) / den
        isb = _paper_B(P, bs) > 0
        if isb and nb < n_each: nb += 1; out.append(P)
        elif not isb and nf < n_each: nf += 1; out.append(P)
    return out


def test_T4_module_sign_agrees_with_paper_condition(sisv):
    d, R0 = sisv
    for P in _cases(15):
        res = B.coefficients(E.TEMPLATES["sis_vaccination"](**P), d, R0)
        assert res["ok"] and res["assumptions_ok"]
        assert (res["a"] > 0) == (_paper_B(P, res["crit"]) > 0)


def test_T4_two_endemic_equilibria_match_paper_quadratic(sisv):
    d, R0 = sisv
    for P in [c for c in _cases(15) if True][:15]:
        m = E.TEMPLATES["sis_vaccination"](**P)
        bs = B.coefficients(m, d, R0)["crit"]
        if _paper_B(P, bs) <= 0: continue
        beta = bs * 0.995; g, dd, phi, s, th = P["gamma"], P["d"], P["phi"], P["sigma"], P["theta"]
        Rv = beta / (dd + g) * (1 - (1 - s) * phi / (dd + th + phi))
        Aq, Bq, Cq = -s * beta, s * (beta - (dd + g)) - (dd + th + s * phi), (dd + g) * (dd + th + phi) * (Rv - 1) / beta
        roots = sorted(x.real for x in np.roots([Aq, Bq, Cq]) if abs(x.imag) < 1e-12 and 0 < x.real < 1)
        eq = B.equilibria(m, {"beta": beta}, n_starts=120, scale=1.0)
        found = sorted(y[1] for y, _ in eq if y[1] > 1e-6)
        assert len(roots) == 2 and np.allclose(roots, found, rtol=1e-4, atol=1e-7)
        stab = {round(y[1], 6): st for y, st in eq}
        assert stab[round(found[1], 6)] and not stab[round(found[0], 6)]      # large stable, small unstable (bistability)


def test_T4_perfect_vaccine_never_backward(sisv):
    d, R0 = sisv
    m = E.TEMPLATES["sis_vaccination"](sigma=1e-9, gamma=2.0, theta=0.01, phi=0.5)    # sigma->0: totally effective vaccine
    assert B.coefficients(m, d, R0)["a"] < 0


# ---------------------------------------------------------------- T5
@pytest.fixture(scope="module")
def tb():
    m = E.TEMPLATES["tb_reinfection"](); d, _ = A.dfe(m); return d, A.ngm(m, d)["R0"]


def test_T5_R0_matches_paper_eq3(tb):
    d, R0 = tb
    mu, mud, r, q, k, c, beta = [sp.Symbol(x, positive=True) for x in "mu mu_d r q k c beta".split()]
    assert sp.simplify(R0 - c * beta * (k + q * mu) / ((mu + k) * (mu + r + mud))) == 0


def test_T5_threshold_pc_matches_paper_eq13(tb):
    d, R0 = tb
    a_of = lambda p: B.coefficients(E.TEMPLATES["tb_reinfection"](p=p), d, R0)["a"]
    assert a_of(0.09) > 0 and a_of(0.03) < 0
    pc = brentq(a_of, 0.001, 0.5, xtol=1e-12)
    mu, q, k, r, md, th, sg = .0167, .05, .0002, 2.0, .1, .3, .05
    Fr = r * th * (k + sg * mu) / (mu * (mu + r + md))
    pc_paper = (k + mu * q) / (mu * (1 - q)) * ((mu * (1 - q) * (mu + r + md) + (mu + r) * (k + mu * q)) / (mu * (mu + r + md)) - Fr)
    assert pc == pytest.approx(pc_paper, rel=1e-8)          # agrees with Eq. 13 to ~15 digits
    assert pc == pytest.approx(0.0639, rel=0.02)            # the paper's quoted example value is ~1.2% lower (rounding/inputs in its figure)


def test_T5_bistability_signature(tb):
    bs = (0.0167 + 0.0002) * (0.0167 + 2 + 0.1) / (60 * (0.0002 + 0.05 * 0.0167)); scale = 100 / 0.0167
    back = B.equilibria(E.TEMPLATES["tb_reinfection"](p=0.09), {"beta": bs * 0.97}, n_starts=150, scale=scale)
    endemic = [(y, st) for y, st in back if y[1] > 1e-6]
    assert len(endemic) == 2 and sorted(st for _, st in endemic) == [False, True] and any(st for y, st in back if y[1] < 1e-6)
    fwd = B.equilibria(E.TEMPLATES["tb_reinfection"](p=0.03), {"beta": bs * 0.97}, n_starts=150, scale=scale)
    assert not [1 for y, _ in fwd if y[1] > 1e-6]
