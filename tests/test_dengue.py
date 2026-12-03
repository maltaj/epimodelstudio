"""T15 Dengue host-vector model: Esteva & Vargas, Mathematical Biosciences 150 (1998) 131-151.

The original paper was read on 18 Nov 2026 (system (1), equations (2)-(12), Fig. 1 captions). Our template is its system (1), including the number m
of alternative hosts (default 0: all bites on humans, as in every figure of the paper). Reproduced below from the printed paper:
  threshold R0 (eq. 5) and R0~ = sqrt(R0); disease-free point; endemic point E2 (eq. 7) with S_H* = (beta + M)/(beta + M R0), I_H*, I_V*;
  eigenvalues of DF(E1) (eq. 8); Lyapunov derivative (eq. 10); coefficients A, B, C of the characteristic polynomial (eq. 12) and AB > C;
  printed numbers: R0 = 0.84 (R0~ = 0.91) for A = 400 and R0 = 10.5 (R0~ = 3.24) for A = 5000, endemic fractions 0.095, 0.00028, 0.00057,
  M = 3494, and the oscillation period 2 pi / 0.0062 = 2.77 years.
Findings: (1) the text of Section 4 says R0 = 10.6 for Fig. 1(c), (d) while the caption says 10.5; the formula gives 10.50. (2) A later restatement
(Yaacob 2007) prints an endemic fraction x0 that is not an equilibrium; the original's S_H* is.
"""
import numpy as np
import pytest
import sympy as sp
from scipy.optimize import fsolve
import epimodelstudio as E
from epimodelstudio import analysis as A, backward as B

NAME = "dengue_esteva_vargas"


@pytest.fixture(autouse=True)
def generous_time_budgets(monkeypatch):
    from epimodelstudio import settings as ST
    monkeypatch.setitem(ST.TIMEOUTS, "r0_eigenvalues_s", 300)
    monkeypatch.setitem(ST.TIMEOUTS, "hurwitz_symbolic_s", 300)


def yaacob(P):
    mu_h, mu_v, Av, b, bhv, bvh, g, N = [P[k] for k in "mu_h mu_v A b beta_hv beta_vh gamma_h N_h".split()]
    alpha, beta, gamma, delta = b * bhv * Av / (mu_v * N), g + mu_h, b * bvh, mu_v
    return dict(alpha=alpha, beta=beta, gamma=gamma, delta=delta, mu_h=mu_h, mu_v=mu_v, Av=Av, N=N,
                R=alpha * gamma / (beta * delta))


def state_from_fractions(c, x, y, z):
    s = dict(Sh=x * c["N"], Ih=y * c["N"], Iv=z * c["Av"] / c["mu_v"])
    s["Rh"] = c["N"] - s["Sh"] - s["Ih"]
    s["Sv"] = c["Av"] / c["mu_v"] - s["Iv"]
    return s


def residual(m, s):
    names, f = A.lam_rhs(m)
    return np.array(f(0, np.array([s[str(n)] for n in names])), float)


def printed(P):
    """The paper's quantities (eq. 5 and 7 and the coefficients of eq. 12), straight from the printed formulas."""
    mu, muv, Av, b, bh, bv, g, N, m = [P[k] for k in "mu_h mu_v A b beta_hv beta_vh gamma_h N_h m".split()]
    beta = b * bv * N / (muv * (N + m)); M = (g + mu) / mu
    R0 = b * b * bh * bv * N * (Av / muv) / ((N + m) ** 2 * muv * (g + mu))
    d = dict(beta=beta, M=M, R0=R0, S=(beta + M) / (beta + M * R0), I=(R0 - 1) / (beta + M * R0), V=beta * (R0 - 1) / (R0 * (beta + M)))
    d["A"] = mu * (beta + M * R0) / (beta + M) + mu * M + muv * R0 * (beta + M) / (beta + M * R0)
    d["B"] = mu ** 2 * M * (beta + M * R0) / (beta + M) + muv * mu * R0 + muv * mu * M * beta * (R0 - 1) / (beta + M * R0)
    d["C"] = muv * mu ** 2 * M * (R0 - 1)
    return d


def system2(P):
    """The paper's three-dimensional system (2) in proportions (S_H, I_H, I_V)."""
    mu, muv, Av, b, bh, bv, g, N, m = [P[k] for k in "mu_h mu_v A b beta_hv beta_vh gamma_h N_h m".split()]
    S, I, V = sp.symbols("S I V")
    k = b * bh * (Av / muv) / (N + m)
    return (S, I, V), [mu * (1 - S) - k * S * V, k * S * V - (g + mu) * I, b * bv * N / (N + m) * (1 - V) * I - muv * V]


PAPER_FIG1 = dict(mu_h=4.57e-5, mu_v=0.25, b=0.5, beta_hv=0.75, beta_vh=1.0, gamma_h=0.1428, N_h=10000.0, m=0.0)
VARIANTS = [dict(), dict(A=400.0), dict(b=0.8, A=3000.0), dict(A=900.0, mu_v=0.1, m=3000.0), dict(gamma_h=0.3, beta_hv=0.5, A=4000.0)]


def test_T15_defaults_are_the_papers_fig_1_cd_values():
    P = E.TEMPLATES[NAME]().parameters
    assert {k: P[k] for k in PAPER_FIG1} == PAPER_FIG1 and P["A"] == 5000.0


def test_T15_printed_numbers_of_fig_1_and_the_text():
    p400 = printed({**E.TEMPLATES[NAME](A=400.0).parameters}); p5000 = printed(E.TEMPLATES[NAME]().parameters)
    assert p400["R0"] == pytest.approx(0.84, abs=0.005) and np.sqrt(p400["R0"]) == pytest.approx(0.91, abs=0.01)     # caption of Fig. 1(a), (b)
    assert p5000["R0"] == pytest.approx(10.5, abs=0.05) and np.sqrt(p5000["R0"]) == pytest.approx(3.24, abs=0.01)    # caption of Fig. 1(c), (d); the text says 10.6
    assert (p5000["S"], p5000["I"], p5000["V"]) == (pytest.approx(0.095, abs=0.0005), pytest.approx(0.00028, abs=0.00001), pytest.approx(0.00057, abs=0.00001))     # we get 0.0953, 0.000289, 0.000579: the paper's 0.00028 and 0.00057 look truncated, not rounded
    seven_day = printed({**PAPER_FIG1, "A": 5000.0, "gamma_h": 1 / 7, "mu_h": 1 / (67 * 365)})
    assert seven_day["M"] == pytest.approx(3494, abs=1)                                                              # Section 4: M = 3494


@pytest.mark.parametrize("kw", VARIANTS)
def test_T15_R0_equals_sqrt_of_the_printed_threshold_and_DFE_matches(kw):
    m = E.TEMPLATES[NAME](**kw); d, free = A.dfe(m); ng = A.ngm(m, d)
    assert free == []
    assert A.to_num(m, ng["R0"]) == pytest.approx(np.sqrt(printed(m.parameters)["R0"]), rel=1e-12)       # R0~ = sqrt(R0), eq. (5)
    dd = {str(k): v for k, v in d.items()}
    assert dd["Sh"] == sp.Symbol("N_h", positive=True) and dd["Ih"] == 0 and dd["Iv"] == 0 and dd["Rh"] == 0
    assert sp.simplify(dd["Sv"] - sp.Symbol("A", positive=True) / sp.Symbol("mu_v", positive=True)) == 0


def state_from_fractions(P, x, y, z):
    Vtot = P["A"] / P["mu_v"]
    s = dict(Sh=x * P["N_h"], Ih=y * P["N_h"], Iv=z * Vtot)
    s["Rh"] = P["N_h"] - s["Sh"] - s["Ih"]; s["Sv"] = Vtot - s["Iv"]
    return s


def residual(m, s):
    names, f = A.lam_rhs(m)
    return np.array(f(0, np.array([s[str(n)] for n in names])), float)


@pytest.mark.parametrize("kw", VARIANTS[:1] + VARIANTS[2:])
def test_T15_printed_endemic_point_eq7_is_an_equilibrium_of_the_template(kw):
    m = E.TEMPLATES[NAME](**kw); P = m.parameters; p = printed(P); assert p["R0"] > 1
    scale = P["mu_h"] * P["N_h"]
    assert np.abs(residual(m, state_from_fractions(P, p["S"], p["I"], p["V"]))).max() < 1e-9 * max(scale, 1.0)


def test_T15_the_restatements_endemic_fraction_is_not_an_equilibrium_but_the_originals_is():
    """Yaacob 2007 prints x0 = (mu_H + beta delta)/(gamma (mu_H + alpha)) (alpha = b beta_H A/(mu_V N_H), beta = gamma_H + mu_H, gamma = b beta_V,
    delta = mu_V); it is off. The original's S_H* of eq. (7) is the equilibrium."""
    m = E.TEMPLATES[NAME](); P = m.parameters; p = printed(P)
    alpha, beta, gamma, delta, mu = P["b"] * P["beta_hv"] * P["A"] / (P["mu_v"] * P["N_h"]), P["gamma_h"] + P["mu_h"], P["b"] * P["beta_vh"], P["mu_v"], P["mu_h"]
    x_restated = (mu + beta * delta) / (gamma * (mu + alpha))
    scale = P["mu_h"] * P["N_h"]
    assert np.abs(residual(m, state_from_fractions(P, p["S"], p["I"], p["V"]))).max() < 1e-9 * scale
    assert np.abs(residual(m, state_from_fractions(P, x_restated, p["I"], p["V"]))).max() > 1e-5 * scale


@pytest.mark.parametrize("kw", VARIANTS[:1] + VARIANTS[3:])
def test_T15_printed_coefficients_A_B_C_and_Routh_Hurwitz(kw):
    P = E.TEMPLATES[NAME](**kw).parameters; p = printed(P)
    x, f = system2(P)
    J = np.array(sp.Matrix(f).jacobian(x).subs({x[0]: p["S"], x[1]: p["I"], x[2]: p["V"]}).evalf(), float)
    cp = np.poly(J)
    assert cp[1:] == pytest.approx([p["A"], p["B"], p["C"]], rel=1e-6)                      # eq. (12), A, B, C as printed
    assert p["A"] * p["B"] > p["C"] > 0 and np.linalg.eigvals(J).real.max() < 0


def test_T15_printed_period_of_the_damped_oscillations():
    P = E.TEMPLATES[NAME]().parameters; p = printed(P)
    x, f = system2(P)
    J = np.array(sp.Matrix(f).jacobian(x).subs({x[0]: p["S"], x[1]: p["I"], x[2]: p["V"]}).evalf(), float)
    im = np.abs(np.linalg.eigvals(J).imag).max()
    assert im == pytest.approx(0.0062, abs=0.0001) and 2 * np.pi / im / 365 == pytest.approx(2.77, abs=0.05)      # Section 4, below Theorem 4.4


def test_T15_printed_DF_E1_eigenvalues_and_lyapunov_derivative():
    P = E.TEMPLATES[NAME](**dict(A=400.0)).parameters
    mu, muv, Av, b, bh, bv, g, N, m = [P[k] for k in "mu_h mu_v A b beta_hv beta_vh gamma_h N_h m".split()]
    x, f = system2(P); S, I, V = x
    J1 = np.array(sp.Matrix(f).jacobian(x).subs({S: 1, I: 0, V: 0}).evalf(), float)
    disc = np.sqrt(complex((g + mu + muv) ** 2 - 4 * muv * (g + mu) * (1 - printed(P)["R0"])))                  # eq. (8) and the line below it
    ev = sorted(np.linalg.eigvals(J1).real); want = sorted([-mu, (-(g + mu + muv) + disc.real) / 2, (-(g + mu + muv) - disc.real) / 2])
    assert ev == pytest.approx(want, rel=1e-9)
    R0 = printed(P)["R0"]; k = b * bh * (Av / muv) / (N + m)
    Vf = k / muv * V + I                                                                                          # eq. (9)
    Vdot = sp.diff(Vf, S) * f[0] + sp.diff(Vf, I) * f[1] + sp.diff(Vf, V) * f[2]
    printed_Vdot = -k * (1 - S) * V - (g + mu) * (1 - R0 * (1 - V)) * I                                           # eq. (10)
    assert abs(float((Vdot - printed_Vdot).subs({S: .3, I: .2, V: .1}))) < 1e-12 and abs(float((Vdot - printed_Vdot).subs({S: .9, I: .05, V: .6}))) < 1e-12


def test_T15_endemic_equilibrium_exists_iff_R_above_one_and_is_stable():
    m = E.TEMPLATES[NAME](); names, f = A.lam_rhs(m); p = printed(m.parameters)
    start = [state_from_fractions(m.parameters, p["S"], p["I"], p["V"])[str(n)] for n in names]
    sol = fsolve(lambda v: f(0, v), start, xtol=1e-12)
    assert min(sol) > 0 and np.abs(f(0, sol)).max() < 1e-6
    assert np.linalg.eigvals(A.jac_num(m, sol)).real.max() < 0                       # endemic point is locally stable
    low = E.TEMPLATES[NAME](A=400.0); pl = printed(low.parameters); assert pl["R0"] < 1
    point = [low.parameters["N_h"], 0, 0, low.parameters["A"] / low.parameters["mu_v"], 0]      # Sh, Ih, Rh, Sv, Iv at the disease-free point
    assert np.linalg.eigvals(A.jac_num(low, point)).real.max() < 0                  # below the threshold the disease-free point is stable
    point_hi = [m.parameters["N_h"], 0, 0, m.parameters["A"] / m.parameters["mu_v"], 0]
    assert np.linalg.eigvals(A.jac_num(m, point_hi)).real.max() > 0                 # above it, unstable


def test_T15_no_backward_bifurcation():
    m = E.TEMPLATES[NAME](); d, _ = A.dfe(m); ng = A.ngm(m, d)
    c = B.coefficients(m, d, ng["R0"])
    assert c["ok"] and not c["backward"]


def test_T15_alternative_hosts_lower_the_threshold_as_the_paper_says():
    """Conclusions: the threshold grows with the share N_H/(N_H + m) of bites that fall on humans, so more alternative hosts (m > 0) lower it."""
    base = printed(E.TEMPLATES[NAME]().parameters)["R0"]
    more = printed(E.TEMPLATES[NAME](m=5000.0).parameters)["R0"]
    assert more < base
    ng_more = A.ngm(E.TEMPLATES[NAME](m=5000.0), A.dfe(E.TEMPLATES[NAME](m=5000.0))[0])
    assert A.to_num(E.TEMPLATES[NAME](m=5000.0), ng_more["R0"]) == pytest.approx(np.sqrt(more), rel=1e-12)
