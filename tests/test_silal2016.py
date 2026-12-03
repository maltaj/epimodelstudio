"""Silal, Little, Barnes & White (2016), Health Systems 5(3):178-191, Appendix A, Models 3 and 6."""
import numpy as np
import pytest
import sympy as sp
from scipy.integrate import solve_ivp
import epimodelstudio as E
from epimodelstudio import analysis as A

BETA = 10 * 7 / 365.25


def _r0(name, **kw):
    m = E.TEMPLATES[name](**kw)
    d, _ = A.dfe(m)
    return m, A.to_num(m, A.ngm(m, d)["R0"])


def test_units_and_registration():
    for n in ("silal_slbi_treatment", "silal_slbi_alternate"):
        m = E.TEMPLATES[n]()
        assert m.time_unit == "week" and m.pop_unit == "people" and not m.warnings


def test_R0_matches_hand_calculation():
    qt, p, rd, r2 = 1 / 1.5, 0.1, 1 / 12, 1.0
    _, r3 = _r0("silal_slbi_treatment")
    assert r3 == pytest.approx(BETA * ((1 - p) * r2 / ((1 - p) * r2 + p * qt)) / ((1 - p) * rd + p * qt), rel=1e-9)
    _, r6 = _r0("silal_slbi_alternate")
    assert r6 == pytest.approx(BETA * ((1 - p) / rd + p * (r2 / (r2 + qt)) / qt), rel=1e-9)
    assert r3 != pytest.approx(r6, rel=0.1)              # same parameters, different structure


def test_models_coincide_without_treatment():
    _, r3 = _r0("silal_slbi_treatment", p=0.0)
    _, r6 = _r0("silal_slbi_alternate", p=0.0)
    assert r3 == pytest.approx(BETA * 12, rel=1e-9) and r6 == pytest.approx(r3, rel=1e-9)


def test_untreated_endemic_prevalence_is_one_minus_inverse_R0():
    m = E.TEMPLATES["silal_slbi_treatment"](p=0.0)
    xs = [m.x[c] for c in m.compartments]
    f = sp.lambdify(xs, [m.rhs[c].subs(m.pvals) for c in m.compartments], "numpy")
    s = solve_ivp(lambda t, y: f(*y), (0, 3000), [m.init[c] for c in m.compartments], method="LSODA", rtol=1e-9, atol=1e-9)
    infected = sum(s.y[m.compartments.index(c), -1] for c in ("L", "B", "I"))
    assert infected == pytest.approx(1000 * (1 - 1 / (BETA * 12)), rel=1e-3)
    assert 560 < infected < 570                           # the paper's figure shows about 570
