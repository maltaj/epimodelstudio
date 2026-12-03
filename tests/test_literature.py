"""Validation against published results. Sources in comments; formulas to be re-checked against primary papers."""
import numpy as np, sympy as sp, pytest
import epimodelstudio as E
from epimodelstudio import analysis as A
from epimodelstudio.model import Model, Flow


def test_T1_sir_demography():
    # R0 = beta*S0/(gamma+mu), S0=Lambda/mu  (van den Driessche 2017, Sec 2.1); EE=(1/R0, mu(R0-1)/beta, .) when Lambda=mu (arXiv 1611.02565)
    m = E.TEMPLATES["sir_demography"](beta=0.5, gamma=0.2, mu=0.01)
    r = E.analyse(m)
    b, g, mu = 0.5, 0.2, 0.01
    assert r["R0num"] == pytest.approx(b / (g + mu))
    ev = sorted(r["J_dfe_eig"].real)
    assert ev[-1] == pytest.approx((g + mu) * (r["R0num"] - 1))      # Sheffield notes: lambda2=(gamma+mu)(R0-1)
    assert ev[0] == pytest.approx(-mu)
    S, I, R = r["ee_num"]
    assert S == pytest.approx(1 / r["R0num"], rel=1e-6)
    assert I == pytest.approx(mu / b * (r["R0num"] - 1), rel=1e-6)
    sym = r["ee_sym"][0]
    assert float(sym[m.x["I"]].subs({**m.pvals})) == pytest.approx(I, rel=1e-9)


def test_T1_threshold_matches_simulation():
    for beta, persists in [(0.18, False), (0.30, True)]:
        m = E.TEMPLATES["sir_demography"](beta=beta, gamma=0.2, mu=0.01)
        r = E.analyse(m)
        assert (r["R0num"] > 1) == persists
        _, y = A.simulate(m, t_end=m.t_end * 20)
        assert (y[1, -1] > 1e-6) == persists


def test_T2_seir_demography():
    # R0 = beta*sigma/((sigma+mu)(gamma+mu))  (arXiv 2609.13668; vdD 2017 Sec 2.2)
    b, s, g, mu = 0.6, 0.2, 0.2, 0.01
    m = E.TEMPLATES["seir_demography"](beta=b, sigma=s, gamma=g, mu=mu)
    r = E.analyse(m)
    assert r["R0num"] == pytest.approx(b * s / ((s + mu) * (g + mu)))
    assert r["ngm"]["F"].shape == (2, 2)
    # all Hurwitz determinants positive iff R0<1
    m2 = E.TEMPLATES["seir_demography"](beta=0.15, sigma=s, gamma=g, mu=mu)
    r2 = E.analyse(m2)
    assert r2["R0num"] < 1 and all(x > 0 for x in r2["rh_num"])
    assert not all(x > 0 for x in r["rh_num"])
    I = r["ee_num"][2]
    assert I == pytest.approx(mu / b * (r["R0num"] - 1), rel=1e-6)   # I* = (mu/beta)(R0-1) for Lambda=mu


def test_T7_closed_sir_final_size_and_continuum():
    # Kermack-McKendrick final size: ln(S0/Sinf) = (beta/gamma)(N - Sinf), N=1, R(0)=0
    m = E.TEMPLATES["sir_closed"](beta=0.5, gamma=0.2)
    r = E.analyse(m)
    assert r["wp"]["closed"]
    assert len(r["free"]) == 2                       # DFE is a continuum: S and R free
    assert r["R0num"] == pytest.approx(0.5 * 0.99 / 0.2)   # control number at S0
    _, y = A.simulate(m, t_end=400)
    from scipy.optimize import brentq
    S0, k = 0.99, 0.5 / 0.2
    Sinf = brentq(lambda s: np.log(S0 / s) - k * (1 - s), 1e-9, S0 - 1e-9)
    assert y[0, -1] == pytest.approx(Sinf, abs=1e-5)


def test_validation_errors():
    with pytest.raises(ValueError):
        Model("bad", ["S", "I"], {"b": 1.0}, [Flow("S", "X", "b*S")], ["I"], dict(S=1, I=0))
    with pytest.raises(ValueError, match="infection=True"):       # forgot infection=True: refused when the model is created
        Model("noinf", ["S", "I", "R"], {"b": 1.0, "g": 1.0},
              [Flow("S", "I", "b*S*I"), Flow("I", "R", "g*I")], ["I"], dict(S=.9, I=.1, R=0))
