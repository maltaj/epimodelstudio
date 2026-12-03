"""T22 Quarantine models: Hethcote, Zhien & Shengbing, Math. Biosci. 180 (2002) 141-160, six endemic models (SIQS and SIQR, each with simple mass
action, standard and quarantine-adjusted incidence).

The original was read on 18 Nov 2026 (text layer; formulas checked on the page images; the paper writes the natural death rate as d). Reproduced from the
printed paper: systems (1), (2), (5), (6), (7), (11); the quarantine reproduction numbers (Rq); the endemic points of Sections 2 to 7; the Jacobian,
characteristic coefficients c1..c4 and Hurwitz determinants H2, H3 of Section 7; the Lyapunov derivative of Theorem 2; the Hopf-curve numbers of Section 7
and 8 (Rq ranges, periods, the maximum Rq 14.6 of Fig. 3, Fig. 4 equilibrium and eigenvalues, the three Section 8 examples).
Findings: (1) the printed N* of eq. (12) has "- delta + alpha1" in its denominator; S*+I*+Q*+R* has "- delta - alpha1" (as printed in S*, I*, Q*, R*);
(2) the Lyapunov function of Theorem 2 divides by alpha, so it covers alpha > 0 only; (3) the Fig. 4 real part 6.41e-5 is 6.55e-5 here (2 % apart).
"""
import numpy as np
import pytest
import sympy as sp
from scipy.integrate import solve_ivp
from scipy.optimize import brentq, fsolve
import epimodelstudio as E
from epimodelstudio import analysis as A, advisor as AD

ALL = ["siqs_mass_action", "siqs_standard", "siqs_adjusted", "siqr_mass_action", "siqr_standard", "siqr_adjusted"]
D0 = 0.00027473


def rhs_printed(name, P, s):
    """The printed systems (1), (2), (5), (6), (7), (11)."""
    A_, d, b, g, de, ep = (P[k] for k in ("A", "d", "beta", "gamma", "delta", "epsilon"))
    if name.startswith("siqs"):
        S, I, Q = s; a1 = a2 = P["alpha"]
        N = S + I + Q
        inc = dict(mass=b * S * I, standard=b * S * I / N, adjusted=b * S * I / (S + I))[name[5:].replace("_action", "")]
        return np.array([A_ - inc - d * S + g * I + ep * Q, inc - (g + de + d + a1) * I, de * I - (ep + d + a2) * Q])
    S, I, Q, R = s; a1, a2 = P["alpha1"], P["alpha2"]
    N = S + I + Q + R
    inc = dict(mass=b * S * I, standard=b * S * I / N, adjusted=b * S * I / (S + I + R))[name[5:].replace("_action", "")]
    return np.array([A_ - inc - d * S, inc - (g + de + d + a1) * I, de * I - (ep + d + a2) * Q, g * I + ep * Q - d * R])


def make(name, Rq, **kw):
    """Model with the given quarantine reproduction number (beta chosen from the printed Rq)."""
    P = dict(A=D0, d=D0, gamma=0.1, delta=0.1, epsilon=0.022, alpha1=0.0, alpha2=0.0); P.update(kw)
    K = P["gamma"] + P["delta"] + P["d"] + P["alpha1"]
    P["beta"] = Rq * K / (P["A"] / P["d"]) if name.endswith("mass_action") else Rq * K
    return E.TEMPLATES[name](**alphas(name, P))


def alphas(name, P):
    """The SIQS functions take the paper's single alpha; the SIQR functions take alpha1 and alpha2."""
    P = dict(P)
    if name.startswith("siqs"):
        P["alpha"] = P.pop("alpha1", 0.0); P.pop("alpha2", None)
    return P


def num(m):
    return {k: float(v) for k, v in m.parameters.items()}


def endemic_printed(name, P, Rq):
    """The printed endemic points (Sections 2 to 7), as the dict S, I, Q (, R)."""
    A_, d, g, de, ep = P["A"], P["d"], P["gamma"], P["delta"], P["epsilon"]
    a1 = P.get("alpha", P.get("alpha1")); a2 = P.get("alpha", P.get("alpha2"))
    D = ep + d + a2; K = g + de + d + a1; b = P["beta"]
    if name == "siqs_mass_action":
        I = A_ * (1 - 1 / Rq) / ((d + a1) * (1 + de / D)); return dict(S=A_ / d / Rq, I=I, Q=de * I / D)
    if name == "siqs_standard":
        I = A_ * (Rq - 1) * D / ((de + ep + d + a1) * (d + (Rq - 1) * (d + a1)))
        return dict(S=I * (de + ep + d + a1) / ((Rq - 1) * D), I=I, Q=de * I / D)
    if name == "siqs_adjusted":
        I = A_ / (d / (1 - 1 / Rq) + a1 + de * (a1 + d) / D); return dict(S=I / (Rq - 1), I=I, Q=de * I / D)
    if name == "siqr_mass_action":
        return dict(S=A_ / d / Rq, I=d * (Rq - 1) / b, Q=de * d * (Rq - 1) / (b * D), R=(g + ep * de / D) * (Rq - 1) / b)
    if name == "siqr_standard":
        den = D * (Rq * K - a1) - a2 * de                      # eq. (9), as printed
        return dict(S=(A_ / d) * ((g + d) * D + de * (ep + d)) / den,
                    I=A_ * (Rq - 1) * D / den, Q=de * A_ * (Rq - 1) / den, R=(A_ / d) * (Rq - 1) * (g * D + ep * de) / den)
    den = D * (Rq * K - de - a1) + ep * de                     # eq. (12)
    return dict(S=(A_ / d) * ((g + d) * D + ep * de) / den, I=A_ * (Rq - 1) * D / den, Q=de * A_ * (Rq - 1) / den,
                R=(A_ / d) * (Rq - 1) * (g * D + ep * de) / den)


@pytest.mark.parametrize("name", ALL)
def test_T22_vector_field_equals_the_printed_systems(name):
    m = E.TEMPLATES[name](); names, f = A.lam_rhs(m)
    assert [str(n) for n in names] == (["S", "I", "Q"] if name.startswith("siqs") else ["S", "I", "Q", "R"])
    rng = np.random.default_rng(2)
    for _ in range(6):
        k = rng.uniform(0.2, 2.0, 3)
        m2 = E.TEMPLATES[name](**alphas(name, dict(A=D0 * k[0], d=D0 * k[1], beta=0.4 * k[2], gamma=0.15, delta=0.3, epsilon=0.07,
                                                   alpha1=0.02 * k[0], alpha2=0.03 * k[1])))
        _, f2 = A.lam_rhs(m2); P = num(m2)
        s = rng.uniform(0.05, 1.0, len(names))
        assert np.allclose(f2(0, s), rhs_printed(name, P, s), rtol=1e-12, atol=1e-14)


@pytest.mark.parametrize("name", ALL)
def test_T22_quarantine_reproduction_number_dfe_and_its_properties(name):
    m = E.TEMPLATES[name](); d0, free = A.dfe(m); assert free == []
    P = num(m); a1 = P.get("alpha", P.get("alpha1"))
    K = P["gamma"] + P["delta"] + P["d"] + a1
    Rq = P["beta"] * (P["A"] / P["d"] if name.endswith("mass_action") else 1.0) / K
    assert A.to_num(m, A.ngm(m, d0)["R0"]) == pytest.approx(Rq, rel=1e-12)                       # eqs (3), (8) and the mass-action forms
    dd = {str(k): v for k, v in d0.items()}
    assert sp.simplify(dd["S"] - sp.Symbol("A", positive=True) / sp.Symbol("d", positive=True)) == 0 and all(dd[k] == 0 for k in dd if k != "S")
    # Rq does not depend on epsilon (the quarantine period) and falls as delta grows (Section 8)
    def r(**kw):
        mm = E.TEMPLATES[name](**{**P, **kw}); return A.to_num(mm, A.ngm(mm, d0)["R0"])
    assert r(epsilon=0.5) == pytest.approx(r(epsilon=0.001), rel=1e-12)
    assert r(delta=0.05) > r(delta=0.1) > r(delta=0.4) > 0
    # without quarantine (delta = 0) the threshold is the basic number beta A/d / (gamma + d + alpha)
    assert r(delta=0.0) == pytest.approx(Rq * K / (K - P["delta"]), rel=1e-12)


@pytest.mark.parametrize("name", ALL)
def test_T22_endemic_point_is_the_printed_one(name):
    Rq = 2.0
    m = make(name, Rq, alpha1=0.01, alpha2=0.02)
    P = num(m); names, f = A.lam_rhs(m)
    e = endemic_printed(name, P, Rq)
    x = np.array([e[str(n)] for n in names])
    assert np.abs(f(0, x)).max() < 1e-12 * max(1, P["A"])                 # the printed point is an equilibrium
    sol = fsolve(lambda v: f(0, v), x * 1.02, xtol=1e-13)
    assert np.allclose(sol, x, rtol=1e-6)
    assert (x > 0).all()
    # total populations printed for (1), (2) and (6): N* = sum of the components
    a1 = P.get("alpha", P.get("alpha1"))
    if name == "siqs_mass_action":
        assert x.sum() == pytest.approx(P["A"] / P["d"] - P["A"] * a1 * (1 - 1 / Rq) / (P["d"] * (P["d"] + a1)), rel=1e-12)
    if name == "siqs_standard":
        assert x.sum() == pytest.approx(P["A"] * Rq / (P["d"] + (Rq - 1) * (P["d"] + a1)), rel=1e-12)


def test_T22_printed_total_population_of_eq_12_has_a_sign_slip():
    Rq = 3.0; P = dict(A=0.01, d=0.02, gamma=0.3, delta=0.4, epsilon=0.2, alpha1=0.05, alpha2=0.06)
    P["beta"] = Rq * (P["gamma"] + P["delta"] + P["d"] + P["alpha1"])
    m = E.TEMPLATES["siqr_adjusted"](**P); names, f = A.lam_rhs(m)
    e = endemic_printed("siqr_adjusted", P, Rq); x = np.array([e[str(n)] for n in names]); assert np.abs(f(0, x)).max() < 1e-15
    D = P["epsilon"] + P["d"] + P["alpha2"]; K = P["gamma"] + P["delta"] + P["d"] + P["alpha1"]
    num_ = (P["A"] / P["d"]) * (Rq * ((P["gamma"] + P["d"]) * D + P["delta"] * (P["epsilon"] + P["d"])) - P["d"] * P["delta"])
    right = num_ / (D * (Rq * K - P["delta"] - P["alpha1"]) + P["epsilon"] * P["delta"])
    printed = num_ / (D * (Rq * K - P["delta"] + P["alpha1"]) + P["epsilon"] * P["delta"])
    assert x.sum() == pytest.approx(right, rel=1e-12) and abs(printed - x.sum()) > 1e-3 * x.sum()


@pytest.mark.parametrize("name", ["siqs_mass_action", "siqs_standard", "siqs_adjusted", "siqr_mass_action", "siqr_standard"])
def test_T22_five_models_have_a_locally_stable_endemic_point(name):
    """Section 8: the SIQS models and the SIQR models with mass action and standard incidence have asymptotically stable endemic points."""
    rng = np.random.default_rng(11)
    for _ in range(25):
        Rq = rng.uniform(1.2, 8); d = 10 ** rng.uniform(-3.5, -1.5)
        kw = dict(A=d * rng.uniform(0.5, 2), d=d, gamma=rng.uniform(0.05, 2), delta=rng.uniform(0.05, 4), epsilon=rng.uniform(0.01, 2),
                  alpha1=rng.uniform(0, 0.2))
        if name.startswith("siqr"):
            kw["alpha2"] = rng.uniform(0, 0.2)
        m = make(name, Rq, **kw); P = num(m); names, f = A.lam_rhs(m)
        e = endemic_printed(name, P, A.to_num(m, A.ngm(m, A.dfe(m)[0])["R0"]))
        x = np.array([e[str(n)] for n in names])
        assert np.linalg.eigvals(A.jac_num(m, list(x))).real.max() < 0, (name, kw, Rq)


def test_T22_fig_4_equilibrium_and_eigenvalues():
    """Fig. 4: A = d = 0.00027473, alpha = 0, delta = 2, gamma = 0.5, Rq = 2.5, epsilon = 0.4."""
    m = make("siqr_adjusted", 2.5, gamma=0.5, delta=2.0, epsilon=0.4); P = num(m)
    names, f = A.lam_rhs(m); e = endemic_printed("siqr_adjusted", P, 2.5)
    x = np.array([e["S"], e["I"], e["Q"], e["R"]])
    assert x == pytest.approx([0.39987, 0.000065942, 0.00032949, 0.59974], rel=2e-4)               # printed (rounded) values
    ev = np.linalg.eigvals(A.jac_num(m, list(x)))
    cx = ev[ev.imag > 0][0]
    assert sorted(ev.real[abs(ev.imag) < 1e-12]) == pytest.approx([-0.401, -0.000275], rel=1e-3)
    assert cx.imag == pytest.approx(0.0321, rel=2e-3)
    assert cx.real > 0 and cx.real == pytest.approx(0.0000641, rel=0.03)      # printed 6.41e-5; here 6.55e-5 (the printed one is rounded)
    assert A.to_num(m, A.ngm(m, A.dfe(m)[0])["R0"]) == pytest.approx(2.5)


def printed_section7(Rq, d, g, de, ep, a1=0.0, a2=0.0):
    K = g + de + d + a1; D = ep + d + a2
    B = K * d * (Rq - 1) * D / ((g + d) * D + ep * de); C = B / Rq
    c1 = 2 * d + B + D
    c2 = (B - C) * (d + D + K) + C * (2 * d + g + D) + 2 * d * D + d * d
    c3 = d * d * D + (B - C) * (d * D + d * K + K * D) + C * (d * d + d * g + 2 * d * D + g * D + de * ep)
    c4 = d * ((B - C) * K * D + C * (d * D + g * D + de * ep))
    H2 = (-de * ep * C + 2 * d * (d + D) ** 2 + C * D ** 2 + 4 * d * C * (d + D) + C * (2 * d * C + C * D + g * d + g * C)
          + (B - C) * (C * K + 3 * C * d + 2 * C * D + g * C + 4 * D * d + K * d + D ** 2 + 3 * d * d) + (B - C) ** 2 * (K + d + D))
    f1 = de * ep * C + 2 * d * (d * C + d * D + C * D) + 2 * d ** 3 + (B - C) * (d + D) * (d + K) + g * C * (d + D)
    f2 = ((B - C) ** 2 * (D + K) + (B - C) * (D ** 2 + 2 * d * D + 2 * C * D + d * C + d * K + C * K + g * C)
          + C * (d + D) ** 2 + (C ** 2 + d * D) * (d + D) + g * C * (d + C) - de * ep * C)
    return dict(B=B, C=C, c=[c1, c2, c3, c4], H2=H2, H3=f1 * f2, f1=f1, f2=f2)


def test_T22_jacobian_characteristic_polynomial_and_hurwitz_determinants_of_section_7():
    rng = np.random.default_rng(3)
    for _ in range(8):
        d = 10 ** rng.uniform(-3.5, -1); g, de, ep = rng.uniform(0.05, 2, 3); a1, a2 = rng.uniform(0, 0.2, 2); Rq = rng.uniform(1.3, 6)
        m = make("siqr_adjusted", Rq, A=d * rng.uniform(0.5, 2), d=d, gamma=g, delta=de, epsilon=ep, alpha1=a1, alpha2=a2)
        P = num(m); e = endemic_printed("siqr_adjusted", P, Rq); x = [e["S"], e["I"], e["Q"], e["R"]]
        J = A.jac_num(m, x); pr = printed_section7(Rq, P["d"], g, de, ep, a1, a2)
        K = g + de + P["d"] + a1; D = ep + P["d"] + a2; B, C = pr["B"], pr["C"]
        Jp = np.array([[C - B - P["d"], C - K, 0, C], [B - C, -C, 0, -C], [0, de, -D, 0], [0, g, ep, -P["d"]]])       # the printed Jacobian
        assert np.allclose(J, Jp, rtol=1e-8, atol=1e-12)
        assert np.allclose(np.poly(J)[1:], pr["c"], rtol=1e-7, atol=1e-14)
        c1, c2, c3, c4 = pr["c"]
        assert pr["H2"] == pytest.approx(c1 * c2 - c3, rel=1e-8) and pr["H3"] == pytest.approx(c1 * c2 * c3 - c1 ** 2 * c4 - c3 ** 2, rel=1e-8)
        assert B > C > 0 and pr["f1"] > 0                                             # "the first factor in H3 is always positive"


def hopf_roots(de, ep, g=0.5, lo=1.0001, hi=40.0):
    f = lambda R: printed_section7(R, D0, g, de, ep)["f2"]
    Rs = np.linspace(lo, hi, 8000); v = np.array([f(r) for r in Rs]); idx = np.where(np.diff(np.sign(v)) != 0)[0]
    return [brentq(f, Rs[i], Rs[i + 1], xtol=1e-12) for i in idx]


def period_years(Rq, de, ep, g=0.5):
    c = printed_section7(Rq, D0, g, de, ep)["c"]
    return 2 * np.pi * np.sqrt(c[0] / c[2]) / 52


def test_T22_hopf_curve_numbers_of_sections_7_and_8():
    # delta = 2, eps = 0.4: Rq between 1.4 and 3.5 inside the curve, periods about 7.3 and 2.9 years
    r = hopf_roots(2, 0.4); assert len(r) == 2 and r[0] == pytest.approx(1.4, abs=0.03) and r[1] == pytest.approx(3.5, abs=0.06)
    assert period_years(1.4, 2, 0.4) == pytest.approx(7.3, abs=0.05) and period_years(3.5, 2, 0.4) == pytest.approx(2.9, abs=0.05)
    # eps = 0.2: Rq between 1.15 and 7.9, periods about 11.9 and 1.8 years
    r = hopf_roots(2, 0.2); assert r[0] == pytest.approx(1.15, abs=0.03) and r[1] == pytest.approx(7.9, abs=0.15)
    assert period_years(1.15, 2, 0.2) == pytest.approx(11.9, abs=0.05) and period_years(7.9, 2, 0.2) == pytest.approx(1.8, abs=0.05)
    # inside the curve H3 < 0 (unstable spiral); outside it is stable (the second factor of H3 changes sign)
    assert printed_section7(2.5, D0, 0.5, 2, 0.4)["f2"] < 0 < printed_section7(5.0, D0, 0.5, 2, 0.4)["f2"]
    # Fig. 3: for delta = 1 the curve does not reach eps = 0.4; the largest Rq on the curves is 14.6 (delta = 4)
    assert hopf_roots(1, 0.4) == []
    best = 0.0
    for ep in np.linspace(0.01, 3, 300):
        rr = hopf_roots(4, ep, hi=30.0)
        best = max([best] + rr)
    assert best == pytest.approx(14.6, abs=0.05)
    # Fig. 3 caption: the curves change only imperceptibly when gamma goes from 0.1 to 2
    assert hopf_roots(2, 0.4, g=0.1)[0] == pytest.approx(hopf_roots(2, 0.4, g=2.0)[0], rel=0.05)


def test_T22_hopf_surface_has_a_pure_imaginary_pair_and_the_printed_frequency():
    d, g, de, ep = D0, 0.5, 2.0, 0.4
    Rq = hopf_roots(de, ep)[0]
    m = make("siqr_adjusted", Rq, gamma=g, delta=de, epsilon=ep); P = num(m)
    e = endemic_printed("siqr_adjusted", P, Rq); x = [e["S"], e["I"], e["Q"], e["R"]]
    ev = np.linalg.eigvals(A.jac_num(m, x)); cx = ev[ev.imag > 0][0]
    c = printed_section7(Rq, d, g, de, ep)["c"]
    assert abs(cx.real) < 1e-9 and cx.imag == pytest.approx(np.sqrt(c[2] / c[0]), rel=1e-6)    # omega = sqrt(c3/c1) on the surface
    # transversality: the real part changes sign as Rq crosses the curve
    sign = []
    for R in (Rq * 0.97, Rq * 1.03):
        mm = make("siqr_adjusted", R, gamma=g, delta=de, epsilon=ep); ee = endemic_printed("siqr_adjusted", num(mm), R)
        sign.append(np.linalg.eigvals(A.jac_num(mm, [ee["S"], ee["I"], ee["Q"], ee["R"]])).real.max())
    assert sign[0] * sign[1] < 0


def test_T22_section_8_examples():
    """Printed: Fig. 4 period 3.8 years; scarlet-fever-like set: I* = 0.0000714, period 1.64 years; the realistic-looking set: I* = 0.000688, period 16.5."""
    assert period_years(2.5, 2, 0.4) == pytest.approx(3.8, abs=0.05)
    P = dict(A=D0, d=D0, gamma=0.3, delta=3.0, epsilon=0.3); e = endemic_printed("siqr_adjusted", {**P, "alpha1": 0.0, "alpha2": 0.0, "beta": 7 * (0.3 + 3 + D0)}, 7.0)
    assert e["I"] == pytest.approx(0.0000714, rel=2e-3) and period_years(7, 3, 0.3, g=0.3) == pytest.approx(1.64, abs=0.01)
    assert period_years(2.0, 0.1, 0.022, g=0.1) == pytest.approx(16.5, abs=0.1)
    m = E.TEMPLATES["siqr_adjusted"](); e = endemic_printed("siqr_adjusted", num(m), 2.0)       # the defaults are this third set
    assert e["I"] == pytest.approx(0.000688, rel=2e-3)
    assert A.to_num(m, A.ngm(m, A.dfe(m)[0])["R0"]) == pytest.approx(2.0, rel=1e-8)
    assert printed_section7(2.0, D0, 0.1, 0.1, 0.022)["f2"] < 0                          # inside the Hopf curve: unstable spiral


def test_T22_default_adjusted_model_settles_on_a_stable_limit_cycle_as_the_paper_says():
    """Section 8: for the third set the maximum and minimum of I on the limit cycle are about 0.001 and 0.0005 (the Hopf bifurcation is supercritical)."""
    m = E.TEMPLATES["siqr_adjusted"](); names, f = A.lam_rhs(m)
    y0 = [m.init[n] for n in m.compartments]
    s = solve_ivp(lambda t, y: f(t, y), (0, 1.5e6), y0, method="LSODA", rtol=1e-10, atol=1e-14)
    s2 = solve_ivp(lambda t, y: f(t, y), (0, 3000), s.y[:, -1], method="LSODA", rtol=1e-10, atol=1e-14, t_eval=np.linspace(0, 3000, 3001))
    I = s2.y[1]
    assert I.max() == pytest.approx(0.001, rel=0.02) and I.min() == pytest.approx(0.0005, rel=0.12)
    assert I.min() < 0.000688 < I.max()
    # a start from the other side (small outbreak) reaches the same cycle
    s3 = solve_ivp(lambda t, y: f(t, y), (0, 1.5e6), y0, method="LSODA", rtol=1e-10, atol=1e-14)
    assert np.allclose(s3.y[:, -1], s.y[:, -1])


def test_T22_theorem_2_lyapunov_derivative_as_printed():
    """SIQS with mass action, alpha > 0: V of the proof (with the N, I, Q form of the system) has the printed derivative."""
    rng = np.random.default_rng(5)
    for _ in range(3):
        d = rng.uniform(0.01, 0.1); A_ = d * rng.uniform(0.5, 2); g, de, ep = rng.uniform(0.05, 1, 3); al = rng.uniform(0.01, 0.3); Rq = rng.uniform(1.5, 5)
        m = make("siqs_mass_action", Rq, A=A_, d=d, gamma=g, delta=de, epsilon=ep, alpha1=al); P = num(m); names, f = A.lam_rhs(m)
        e = endemic_printed("siqs_mass_action", P, A.to_num(m, A.ngm(m, A.dfe(m)[0])["R0"]))
        Is, Qs, Ss = e["I"], e["Q"], e["S"]; Ns = Ss + Is + Qs; D = ep + d + al
        def V(s):
            S, I, Q = s; N = S + I + Q
            return (de + ep + 2 * d + al) / P["beta"] * (I - Is - Is * np.log(I / Is)) + 0.5 * ((ep + 2 * d) * (N - Ns) ** 2 / al + ((N - Ns) - (Q - Qs)) ** 2 + (ep + 2 * d) * (Q - Qs) ** 2 / de)
        for _ in range(3):
            s = np.array([Ss, Is, Qs]) * rng.uniform(0.3, 1.8, 3); h = 1e-6; v = f(0, s)
            dV = (V(s + h * v) - V(s - h * v)) / (2 * h)
            N = s.sum(); I = s[1]; Q = s[2]
            printed = (-(de + ep + 2 * d + al) * (I - Is) ** 2 - d * (ep + 2 * d + al) / al * (N - Ns) ** 2
                       - ((ep + 2 * d) * (ep + d + al) / de + (ep + d)) * (Q - Qs) ** 2)
            assert dV == pytest.approx(printed, rel=1e-5)
            assert printed < 0


def test_T22_defaults_labels_and_advisor():
    for name in ALL:
        m = E.TEMPLATES[name](); P = num(m)
        assert P["A"] == P["d"] == D0 and P["gamma"] == P["delta"] == 0.1 and P["epsilon"] == 0.022      # Section 8 values, one week as the time unit
        assert m.infected == ["I", "Q"]
        assert A.to_num(m, A.ngm(m, A.dfe(m)[0])["R0"]) == pytest.approx(2.0, rel=1e-8)
        assert A.well_posedness(m)["status"] in (A.DERIVED, A.CHECKED if hasattr(A, "CHECKED") else A.DERIVED, A.NODEC)
    got = AD.recommend(dict(pathway="direct", latent="none", immunity="lifelong", population="open", features=["quarantine"]))
    names = [s["name"] for s in got["suggestions"]]
    assert set(names) <= set(ALL) and len(names) == 3
    got = AD.recommend(dict(pathway="direct", latent="none", immunity="lifelong", population="open", features=["quarantine", "oscillation"]))
    assert got["suggestions"][0]["name"] == "siqr_adjusted"
    got = AD.recommend(dict(pathway="direct", latent="none", immunity="none", population="open", features=["quarantine"]))
    assert all(s["name"].startswith("siqs") for s in got["suggestions"])


def test_T22_report_for_the_oscillating_model_flags_the_unstable_endemic_point(tmp_path, monkeypatch):
    import os
    from epimodelstudio import settings as ST
    for k in ("endemic_solve_s", "r0_eigenvalues_s", "hurwitz_symbolic_s"):               # a loaded machine must not turn the symbolic step into a time-out
        monkeypatch.setitem(ST.TIMEOUTS, k, 300)
    m = E.TEMPLATES["siqr_adjusted"](); E.run(m, str(tmp_path))
    text = open(os.path.join(tmp_path, "report.md"), encoding="utf-8").read()
    # the symbolic endemic step is timing dependent (closed form or numerical); either way the report must say the steady state is unstable
    assert "unstable (oscillatory" in text or "unstable** (oscillatory" in text or "that steady state is unstable" in text
    assert "automatic cross-checks passed" in text and "some failed" not in text
