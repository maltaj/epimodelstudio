"""T28  SEIR with gamma-distributed latent and infectious periods: Wearing, Rohani & Keeling, PLoS Medicine 2(7):e174 (2005).

Read on 18 Nov 2026 (text layer; equation (4) and the numbers of Section 'Estimating R0 from Trajectory Matching' checked on the page images). The paper puts the
model equations in its supplement (Protocol S1, not available); the main text defines the structure: an exposed class with m subclasses (progression rate m*sigma) and
an infectious class with n subclasses (rate n*gamma), infection beta S I/N, mean periods 1/sigma and 1/gamma. The template follows that description.
Reproduced: the growth-rate relation (4) between R0 and the initial growth rate lambda, for several (m, n); its special cases (m = n = 1: (1 + lambda/sigma)(1 + lambda/gamma);
no latent class: 1 + lambda/gamma); the paper's statements about the effect of m, n and of ignoring the latent period; Fig. 2A's surfaces; the SEIR estimate R0 = 16.9.
Finding: the paper prints R0 = 4.38 for the SIR model (n = 1, 1/gamma = 2.2 d, lambda = 1.0837 per day); equation (4) gives 1 + lambda/gamma = 3.38 from those inputs.
Not in the library: the contact-tracing and isolation model of Protocol S1, and the influenza trajectory fits (Fig. 3: R0 3.74 for SIR, 35.9 for the SEIR best fit)."""
import numpy as np
import pytest
import epimodelstudio as E
from epimodelstudio import analysis as A


def R0_from_growth(lam, sigma, gamma, m, n):
    """Equation (4); sigma = 0 stands for 'no latent period'."""
    latent = 1.0 if sigma == 0 else (lam / (sigma * m) + 1) ** m
    return lam * latent / (gamma * (1 - (lam / (gamma * n) + 1) ** (-n)))


def growth_rate(P, m, n):
    """Dominant eigenvalue of the model's Jacobian at the disease-free state (numerical)."""
    mod = E.TEMPLATES["erlang_seir"](stages=m, infectious_stages=n, **P); names, f = A.lam_rhs(mod)
    y0 = np.zeros(len(names)); y0[0] = 1.0
    h = 1e-7; J = np.array([(f(0, y0 + h * e) - f(0, y0 - h * e)) / (2 * h) for e in np.eye(len(names))]).T
    return max(np.linalg.eigvals(J).real)


@pytest.mark.parametrize("m,n", [(1, 1), (2, 2), (3, 1), (1, 4), (5, 3), (4, 6)])
def test_T28_equation_4_links_R0_and_the_growth_rate_of_the_template(m, n):
    P = dict(beta=0.9, sigma=0.35, gamma=0.2, mu=0.0)                      # no demography, as in the paper's growth-rate analysis
    lam = growth_rate(P, m, n)
    assert lam > 0
    assert R0_from_growth(lam, P["sigma"], P["gamma"], m, n) == pytest.approx(P["beta"] / P["gamma"], rel=1e-6)


def test_T28_special_cases_of_equation_4():
    lam, s, g = 0.4, 0.3, 0.25
    assert R0_from_growth(lam, s, g, 1, 1) == pytest.approx((1 + lam / s) * (1 + lam / g), rel=1e-12)            # classical SEIR
    assert R0_from_growth(lam, 0, g, 1, 1) == pytest.approx(1 + lam / g, rel=1e-12)                             # SIR
    big = R0_from_growth(lam, s, g, 4000, 4000)                                                                 # fixed periods
    assert big == pytest.approx(np.exp(lam / s) * lam / (g * (1 - np.exp(-lam / g))), rel=2e-3)


def test_T28_printed_numbers_SEIR_16_9_reproduced_SIR_4_38_is_not():
    lam = 1.0837
    assert round(R0_from_growth(lam, 1 / 2.6, 1 / 2.1, 2, 2), 1) == 16.9                                        # printed 16.9
    sir = R0_from_growth(lam, 0, 1 / 2.2, 1, 1)
    assert round(sir, 2) == 3.38 and round(sir, 2) != 4.38                                                      # the paper prints 4.38
    assert abs(R0_from_growth(lam, 0, 1 / 3.119, 1, 1) - 4.38) < 0.01                                           # 4.38 would need 1/gamma = 3.12 d


def test_T28_papers_statements_on_how_m_and_n_move_the_estimate():
    lam, s, g = 100.0 / 365.0, 1 / 7.0, 1 / 7.0                                                                 # Fig. 2A: lambda 100 per year, periods of 1 week, in days
    base = R0_from_growth(lam, s, g, 1, 1)
    assert R0_from_growth(lam, s, g, 1, 8) < base < R0_from_growth(lam, s, g, 8, 1)                             # more n lowers, more m raises R0
    for m in (1, 3, 8):
        for n in (1, 3, 8):
            assert R0_from_growth(lam, 0, g, m, n) < R0_from_growth(lam, s, g, m, n)                            # ignoring the latent period gives a lower estimate
    assert base == pytest.approx((1 + lam / s) * (1 + lam / g), rel=1e-12) and 8 < (1 + 100 / 365 * 7) ** 2 < 9      # Fig. 2A lower grey surface (about 8.5)
    upper = np.exp(lam / s) * lam / (g * (1 - np.exp(-lam / g)))
    assert 14 < upper < 16                                                                                      # upper grey surface (about 15)


def test_T28_template_R0_matches_the_analytic_value_with_demography():
    for m, n, mu in [(2, 3, 0.01), (1, 1, 0.02), (4, 2, 0.005)]:
        mod = E.TEMPLATES["erlang_seir"](stages=m, infectious_stages=n, mu=mu); P = mod.parameters
        q = n * P["gamma"] / (n * P["gamma"] + mu)
        want = P["beta"] * (m * P["sigma"] / (m * P["sigma"] + mu)) ** m * (1 - q ** n) / mu
        got = A.to_num(mod, A.ngm(mod, A.dfe(mod)[0])["R0"])
        assert got == pytest.approx(want, rel=1e-10)


def test_T28_one_infectious_stage_is_the_old_template_unchanged():
    old = E.TEMPLATES["erlang_seir"](stages=3); new = E.TEMPLATES["erlang_seir"](stages=3, infectious_stages=1)
    assert old.compartments == new.compartments == ["S", "E1", "E2", "E3", "I", "R"] and old.infected == ["E1", "E2", "E3", "I"]
    assert [(f.src, f.dst, f.rate) for f in old.flows] == [(f.src, f.dst, f.rate) for f in new.flows]


def test_T28_gamma_infectious_period_steepens_the_epidemic_and_shortens_it():
    """Paper, Fig. 1B: same R0 and same mean infectious period, no births or deaths: larger n gives a higher, earlier and shorter epidemic."""
    from scipy.integrate import solve_ivp
    res = {}
    for n in (1, 20):
        mod = E.TEMPLATES["erlang_seir"](stages=1, infectious_stages=n, beta=5.0, sigma=1e6, gamma=1.0, mu=0.0)   # sigma huge: no effective latent delay
        names, f = A.lam_rhs(mod); y0 = [0.999999] + [0.0] * (len(names) - 1); y0[names.index(next(x for x in names if str(x) == ("I" if n == 1 else "I1")))] = 1e-6
        sol = solve_ivp(f, (0, 40), y0, method="LSODA", rtol=1e-10, atol=1e-14, t_eval=np.linspace(0, 40, 4000))
        inf = sum(sol.y[i] for i, x in enumerate(names) if str(x).startswith("I") or str(x).startswith("E"))
        res[n] = (inf.max(), sol.t[int(inf.argmax())], sol.t[np.where(inf > 1e-3)[0][[0, -1]]])
    assert res[20][0] > res[1][0] and res[20][1] < res[1][1]                                                      # higher peak, earlier
    assert (res[20][2][1] - res[20][2][0]) < (res[1][2][1] - res[1][2][0])                                         # shorter epidemic
