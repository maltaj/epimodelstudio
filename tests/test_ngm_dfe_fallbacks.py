"""Fallbacks found by a published vector-host model (Madito et al. 2026): a max() clamp in a rate, and a next-generation matrix too large to simplify."""
import numpy as np
import pytest
import epimodelstudio as E
from epimodelstudio import analysis as A, settings as ST
from epimodelstudio.model import Model, Flow


def clamp_model():
    # logistic recruitment with a clamp, as in max(0, 1 - M/K)
    return Model("clamped recruitment", ["S", "I"], dict(r=1.0, K=1000.0, beta=0.5, gamma=0.2, d=0.1),
                 [Flow(None, "S", "r*max(0, 1-(S+I)/K)*(S+I)"), Flow("S", "I", "beta*S*I/(S+I)", infection=True), Flow("I", "S", "gamma*I"),
                  Flow("S", None, "d*S"), Flow("I", None, "d*I")], ["I"], dict(S=500.0, I=1.0), t_end=200)


def test_dfe_resolves_a_clamp_and_says_so():
    m = clamp_model()
    d, free = A.dfe(m)
    assert A.to_num(m, d[m.x["S"]]) == pytest.approx(1000 * (1 - 0.1 / 1.0))
    assert any("max/min" in n for n in m.dfe_notes)


def test_dfe_failure_is_a_plain_model_error(monkeypatch):
    m = clamp_model()
    def boom(*a, **k): raise NotImplementedError("could not solve")
    monkeypatch.setattr(A.sp, "solve", boom)
    from epimodelstudio.validate import ModelError
    with pytest.raises(ModelError, match="disease-free equilibrium could not be found"):
        A.dfe(m)


def test_ngm_time_limit_falls_back_to_numbers(monkeypatch):
    m = E.TEMPLATES["seir_demography"]()
    d, _ = A.dfe(m)
    exact = float(A.to_num(m, A.ngm(m, d)["R0"]))
    monkeypatch.setitem(ST.TIMEOUTS, "ngm_symbolic_s", 0.001)
    got = A.ngm(m, d)
    assert got["closed_form"] is False and got.get("simplify_timeout")
    assert float(A.to_num(m, got["R0"])) == pytest.approx(exact, rel=1e-8)
    f = A.lam(sorted(got["K"].free_symbols, key=str), got["K"])        # the unevaluated product F V^-1 is usable numerically
    assert f is not None


def vector_host_trimmed():
    """Trimmed from Madito et al. 2026 (BMC Public Health 26:674): aquatic stages with a clamped logistic term, adult mosquitoes, a host SEAIR chain.
    Constant weather. Kept small so the test is fast; the full model has 15 compartments and takes minutes."""
    M, H = "(Sm+Em+Im)", "(S+E+A+I+R)"
    P = dict(Km=1e5, ne=300, theta=0.25, ke=0.5, kl=0.14, kp=0.33, mue=0.1, mul=0.07, mup=0.14, mum=0.1, gm=0.1, a=0.3, b=0.7, c=0.9,
             muh=0.01, gh=0.08, pa=0.1, delta=0.05, rho=0.03)
    F = [Flow(None, "Ea", f"ne*theta*max(0,1-{M}/Km)*{M}"), Flow("Ea", "La", "ke*Ea"), Flow("Ea", None, "mue*Ea"), Flow("La", "Pa", "kl*La"),
         Flow("La", None, "mul*La"), Flow("Pa", "Sm", "kp*Pa"), Flow("Pa", None, "mup*Pa"),
         Flow("Sm", "Em", f"a*b*(A+I)/{H}*Sm", infection=True), Flow("Sm", None, "mum*Sm"), Flow("Em", "Im", "gm*Em"), Flow("Em", None, "mum*Em"),
         Flow("Im", None, "mum*Im"), Flow(None, "S", f"muh*{H}"), Flow("S", "E", f"a*c*Im/{H}*S", infection=True),
         Flow("E", "A", "pa*gh*E"), Flow("E", "I", "(1-pa)*gh*E"), Flow("A", "R", "delta*A"), Flow("I", "R", "delta*I"), Flow("R", "S", "rho*R")]
    F += [Flow(c, None, f"muh*{c}") for c in ["S", "E", "A", "I", "R"]]
    init = dict(Ea=1e4, La=5e3, Pa=3e3, Sm=3e4, Em=1e4, Im=5e3, S=5e4, E=5e3, A=1e3, I=2e3, R=1e3)
    return Model("trimmed vector-host with clamp", list(init), P, F, ["Em", "Im", "E", "A", "I"], init, t_end=300)


def test_trimmed_vector_host_with_clamp_runs_through_analysis(monkeypatch):
    import time
    monkeypatch.setitem(ST.TIMEOUTS, "ngm_symbolic_s", 5)
    m = vector_host_trimmed()
    t = time.time()
    # the two steps that failed on the full model (disease-free state with a clamp, next-generation matrix)
    d, _ = A.dfe(m)
    ng = A.ngm(m, d)
    assert time.time() - t < 120
    R0 = A.to_num(m, ng["R0"])
    assert np.isfinite(R0) and R0 > 0
