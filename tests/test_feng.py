"""T29: Feng, Castillo-Chavez & Capurro (2000), TB with exogenous reinfection, model (1.1)."""
import numpy as np
from scipy.integrate import solve_ivp
import epimodelstudio as E
from epimodelstudio import analysis as A

def mk(**kw):
    return E.TEMPLATES["tb_feng_exogenous"](**kw)

def test_R0_formula():
    m = mk(); v = m.parameters
    R = v["beta"] * v["c"] / (v["mu"] + v["r"] + v["d"]) * v["k"] / (v["mu"] + v["k"])
    d, _ = A.dfe(m); ng = A.ngm(m, d)
    assert abs(float(ng["R0"].subs({s: v[s.name] for s in ng["R0"].free_symbols})) - R) < 1e-9
    assert abs(R - 0.872) < 2e-3

def test_R0_independent_of_p():
    a = mk(p=0.0); b = mk(p=0.9)
    d, _ = A.dfe(a); r1 = A.ngm(a, d)["R0"]
    d, _ = A.dfe(b); r2 = A.ngm(b, d)["R0"]
    assert "p" not in {s.name for s in r1.free_symbols} and "p" not in {s.name for s in r2.free_symbols}

def test_fig2_bistability_endemic_795():
    m = mk(); names, f = A.lam_rhs(m)
    s = solve_ivp(f, (0, 5000), [25020 - 6000, 0, 6000, 0], method="LSODA", rtol=1e-10, atol=1e-10)
    assert abs(s.y[2, -1] - 795) < 2
    s = solve_ivp(f, (0, 5000), [25020 - 3000, 0, 3000, 0], method="LSODA", rtol=1e-10, atol=1e-10)
    assert s.y[2, -1] < 1e-2

def test_paper_mu_literal_does_not_give_795():
    """Finding: with the printed mu = 0.016 the stable endemic level is not 795 for the same beta*c."""
    m = mk(mu=0.016); names, f = A.lam_rhs(m)
    s = solve_ivp(f, (0, 30000), [417 / 0.016 - 6000, 0, 6000, 0], method="LSODA", rtol=1e-10, atol=1e-10)
    assert abs(s.y[2, -1] - 795) > 10 or s.y[2, -1] < 1e-6

def test_p0_threshold():
    v = mk().parameters; D = v["k"] / (v["mu"] + v["k"]); Q = v["k"] / (v["mu"] + v["r"])
    p0 = (1 + Q) * D / (1 - D)
    assert abs(p0 - 0.3007) < 1e-3 and v["p"] > p0

def test_no_bistability_when_p_small():
    m = mk(p=0.05); names, f = A.lam_rhs(m)
    s = solve_ivp(f, (0, 8000), [25020 - 6000, 0, 6000, 0], method="LSODA", rtol=1e-10, atol=1e-10)
    assert s.y[2, -1] < 1e-3
