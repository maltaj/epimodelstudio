"""T27  SIWR waterborne pathogen model, Tien & Earn, Bull. Math. Biol. 72 (2010) 1506-1533, scaled system (2).

Read on 18 Nov 2026 (text layer; equations checked on the page images). Reproduced: system (1)/(2); R0 (7) through F and V^-1 (6a, 6b); the endemic state (8); the
growth rate (9) and its relation (12) to R0; Proposition 1 and bounds (19); Proposition 2 and (17); the Jacobian (20) and coefficients a1, a2, a3 (21) with
Routh-Hurwitz; the Lyapunov function (24) of Proposition 3 (global stability); the final-size relation (27) and its extension (28); the quasi-steady-state
reduction (29); the printed numbers of Figs. 2 and 3 (R0 9.3 and 4.5; 2.6 and 2.7; infectious periods 12.6 and 22.5 days).
Finding: the template that the library had before (cholera_two_pathways, from the primer of van den Driessche 2017) is the special case xi = mu; the original has
its own decay rate xi of the pathogen in the water. The new template follows the original."""
import numpy as np
import pytest
import sympy as sp
from scipy.integrate import solve_ivp
import epimodelstudio as E
from epimodelstudio import analysis as A

NAME = "cholera_tien_earn"


def make(**kw):
    return E.TEMPLATES[NAME](**kw)


def printed_rhs(P, s):
    S, I, R, W = s
    bI, bW, g, xi, mu = (P[k] for k in ("betaI", "betaW", "gamma", "xi", "mu"))
    return np.array([mu - bW * W * S - bI * S * I - mu * S, bW * W * S + bI * S * I - (g + mu) * I, g * I - mu * R, xi * (I - W)])


def R0_of(P):
    return (P["betaI"] + P["betaW"]) / (P["gamma"] + P["mu"])


def endemic(P):
    s = 1 / R0_of(P); i = P["mu"] / (P["gamma"] + P["mu"]) * (1 - s)
    return s, i, i


def params(rng, mu=True):
    return dict(betaI=rng.uniform(0.05, 1), betaW=rng.uniform(0.05, 1), gamma=rng.uniform(0.05, 0.4), xi=rng.uniform(0.02, 0.6), mu=rng.uniform(0.005, 0.05) if mu else 0.0)


def test_T27_vector_field_equals_printed_system_2():
    rng = np.random.default_rng(5)
    for _ in range(10):
        P = params(rng); m = make(**P); names, f = A.lam_rhs(m)
        assert [str(n) for n in names] == ["S", "I", "R", "W"]
        s = rng.uniform(0.05, 1, 4)
        assert np.allclose(f(0, s), printed_rhs(P, s), rtol=1e-12, atol=1e-14)


def test_T27_defaults_are_fig_3_and_printed_numbers_of_figs_2_and_3():
    m = make(); P = m.parameters
    assert (P["betaI"], P["betaW"], P["gamma"], P["xi"], P["mu"]) == (0.1072, 0.1072, 0.0793, 0.0333, 0.0)
    assert m.init == dict(S=0.99, I=0.01, R=0.0, W=0.0) and m.t_end == 258
    assert round(R0_of(P), 1) == 2.7 and round(1 / P["gamma"], 1) == 12.6                  # Fig. 3 SIWR: R0 2.7, infectious period 12.6 days
    assert round(0.1176 / 0.0445, 1) == 2.6 and round(1 / 0.0445, 1) == 22.5               # Fig. 3 fitted SIR
    f2 = dict(betaI=0.6217, betaW=0.6217, gamma=0.1340, mu=0.0)
    assert round(R0_of(f2), 1) == 9.3 and round(0.6509 / 0.1431, 1) == 4.5                 # Fig. 2


def test_T27_R0_equation_7_through_F_and_Vinverse():
    m = make(); d, free = A.dfe(m); ng = A.ngm(m, d)
    bI, bW, g, mu = (sp.Symbol(k, positive=True) for k in ("betaI", "betaW", "gamma", "mu"))
    assert free == [] and sp.simplify(ng["R0"] - (bI + bW) / (g + mu)) == 0
    rng = np.random.default_rng(1)
    for _ in range(10):
        P = params(rng)
        F = np.array([[P["betaI"], P["betaW"]], [0, 0]]); Vi = np.array([[1 / (P["gamma"] + P["mu"]), 0], [1 / (P["gamma"] + P["mu"]), 1 / P["xi"]]])
        assert max(abs(np.linalg.eigvals(F @ Vi))) == pytest.approx(R0_of(P), rel=1e-12)           # (6a), (6b), (7)


def test_T27_endemic_state_equation_8_and_local_stability_21_22():
    rng = np.random.default_rng(2)
    for _ in range(12):
        P = params(rng)
        if R0_of(P) <= 1.05: continue
        s, i, w = endemic(P); m = make(**P); _, f = A.lam_rhs(m)
        assert np.allclose(f(0, [s, i, 1 - s - i, w]), 0, atol=1e-13)
        bI, bW, g, xi, mu = (P[k] for k in ("betaI", "betaW", "gamma", "xi", "mu"))
        J = np.array([[-mu / s, -bI * s, -bW * s], [mu * (1 / s - 1), bI * s - (g + mu), bW * s], [0, xi, -xi]])      # (20)
        a1 = xi + bW * s + mu / s
        a2 = mu * (bI * (1 - s) + xi / s + bW); a3 = xi * mu * (1 - s) * (bI + bW)                                   # (21)
        c = np.poly(J)
        assert np.allclose(c[1:], [a1, a2, a3], rtol=1e-9) and a1 * a2 - a3 > 0 and np.all(np.linalg.eigvals(J).real < 0)    # (22)
    # the engine's own symbolic endemic state equals (8)
    m = make(betaI=0.3, betaW=0.2, gamma=0.1, xi=0.1, mu=0.01); sols, st, _ = A.endemic(m, closed=False)
    s, i, w = endemic(m.parameters)
    assert st == A.DERIVED and len(sols) == 1
    got = [float(sols[0][m.x[k]].subs(m.pvals)) for k in ("S", "I", "W")]
    assert np.allclose(got, [s, i, w], rtol=1e-12)


def test_T27_growth_rate_9_relation_12_and_bounds_19():
    rng = np.random.default_rng(3)
    for _ in range(15):
        P = params(rng, mu=False) if rng.random() < .5 else params(rng)
        bI, bW, g, xi, mu = (P[k] for k in ("betaI", "betaW", "gamma", "xi", "mu"))
        if R0_of(P) <= 1.05: continue
        lt = bI - (g + mu)                                                                                       # (10)
        lam = (bI - mu - g - xi + np.sqrt((bI - mu - g + xi) ** 2 + 4 * xi * bW)) / 2                            # (9)
        J = np.array([[-mu, -bI, -bW], [0, bI - g - mu, bW], [0, xi, -xi]])
        assert lam == pytest.approx(max(np.linalg.eigvals(J).real), rel=1e-10) and lam >= lt - 1e-15             # (11)
        TI, TW = 1 / (g + mu), 1 / xi
        assert R0_of(P) == pytest.approx(1 + TI * lam * (1 + TW * (lam - lt)), rel=1e-10)                        # (12)
        assert 1 + TI * lam <= R0_of(P) + 1e-12 <= 1 + TI * TW * lam * (lam + g + mu + xi) + 1e-9               # (19)


def test_T27_proposition_2_derivative_17_is_negative_and_correct():
    g, mu, xi, R0 = 0.1, 0.01, 0.05, 3.0
    def lam_of(bW):
        bI = R0 * (g + mu) - bW
        return (bI - mu - g - xi + np.sqrt((bI - mu - g + xi) ** 2 + 4 * xi * bW)) / 2
    for bW in (0.05, 0.1, 0.2):
        h = 1e-6; num = (lam_of(bW + h) - lam_of(bW - h)) / (2 * h)
        bI = R0 * (g + mu) - bW; lam = lam_of(bW); lt = bI - (g + mu)
        printed = lam / ((lt - lam) - (xi + lam))                                                                # (17)
        assert num == pytest.approx(printed, rel=1e-5) and num < 0


def test_T27_proposition_3_global_stability_and_lyapunov_function_24():
    rng = np.random.default_rng(4); n = 0
    for _ in range(6):
        P = params(rng)
        if R0_of(P) <= 1.3: continue
        s_, i_, w_ = endemic(P); m = make(**P); _, f = A.lam_rhs(m)
        a = rng.dirichlet([1, 1, 1]); y0 = [a[0], a[1], a[2], rng.uniform(0, 1.2)]
        T = 4000.0
        sol = solve_ivp(f, (0, T), y0, method="LSODA", rtol=1e-10, atol=1e-13, t_eval=np.linspace(0, T, 4000))
        S, I, R, W = sol.y
        assert np.allclose([S[-1], I[-1], W[-1]], [s_, i_, w_], atol=2e-5)                                       # converges to x*
        V = S - s_ * np.log(S) + I - i_ * np.log(I) + (P["betaW"] / (P["betaI"] + P["betaW"])) * (P["gamma"] + P["mu"]) / P["xi"] * (W - w_ * np.log(W))   # (24)
        assert np.all(np.diff(V) <= 1e-9)                                                                         # V decreases along the solution
        n += 1
    assert n >= 3


def test_T27_final_size_27_and_28():
    from scipy.optimize import brentq
    P = dict(betaI=0.4, betaW=0.3, gamma=0.2, xi=0.1, mu=0.0); R0 = R0_of(P); m = make(**P); _, f = A.lam_rhs(m)
    Z = brentq(lambda z: z - (1 - np.exp(-R0 * z)), 0.1, 1.0)
    e = 1e-9; sol = solve_ivp(f, (0, 4000), [1 - e, e, 0, 0], method="LSODA", rtol=1e-12, atol=1e-15)
    assert 1 - sol.y[0][-1] == pytest.approx(Z, abs=2e-4)                                                         # (27)
    w0 = 0.3; sol = solve_ivp(f, (0, 4000), [1 - e, e, 0, w0], method="LSODA", rtol=1e-12, atol=1e-15)
    Z2 = brentq(lambda z: z - (1 - np.exp(-R0 * z - P["betaW"] / P["xi"] * w0)), 0.1, 1.0)
    assert 1 - sol.y[0][-1] == pytest.approx(Z2, abs=2e-4)                                                        # (28)


def test_T27_fast_water_dynamics_reduce_to_SIR_with_sum_of_betas_29():
    P = dict(betaI=0.3, betaW=0.2, gamma=0.1, xi=200.0, mu=0.01); m = make(**P); _, f = A.lam_rhs(m)
    y0 = [0.99, 0.01, 0.0, 0.01]
    sol = solve_ivp(f, (0, 120), y0, method="Radau", rtol=1e-10, atol=1e-13, t_eval=np.linspace(0, 120, 60))
    sir = lambda t, y: [P["mu"] - (0.5) * y[0] * y[1] - P["mu"] * y[0], 0.5 * y[0] * y[1] - (P["gamma"] + P["mu"]) * y[1], P["gamma"] * y[1] - P["mu"] * y[2]]
    ref = solve_ivp(sir, (0, 120), y0[:3], method="LSODA", rtol=1e-10, atol=1e-13, t_eval=np.linspace(0, 120, 60))
    assert np.max(abs(sol.y[1] - ref.y[1])) < 5e-3                                                                # slow flow (29)


def test_T27_old_library_template_is_the_special_case_xi_equals_mu():
    old = E.TEMPLATES["cholera_two_pathways"](); P = old.parameters           # bI, bB, gamma, d, x, Npop = 1
    new = make(betaI=P["bI"], betaW=P["bB"] * P["x"] / P["d"], gamma=P["gamma"], xi=P["d"], mu=P["d"])
    _, fo = A.lam_rhs(old); _, fn = A.lam_rhs(new)
    so = solve_ivp(fo, (0, 300), [0.99, 0.01, 0.0, 0.0], method="LSODA", rtol=1e-10, atol=1e-13, t_eval=np.linspace(0, 300, 40))
    sn = solve_ivp(fn, (0, 300), [0.99, 0.01, 0.0, 0.0], method="LSODA", rtol=1e-10, atol=1e-13, t_eval=np.linspace(0, 300, 40))
    assert np.allclose(so.y[:3], sn.y[:3], atol=1e-8)                                                              # same S, I, R
    assert np.allclose(sn.y[3], P["d"] * so.y[3] / P["x"], atol=1e-8)                                              # w = xi B / alpha N


def test_T27_report_runs_and_default_numbers(tmp_path):
    r = E.run(make(), str(tmp_path))
    assert r["R0num"] == pytest.approx(0.2144 / 0.0793 * 0.99, rel=2e-3) or r["R0num"] == pytest.approx(2.70, abs=0.01)
    assert not [x for x in r["verif"]["rows"] if x["status"] == "fail"]
