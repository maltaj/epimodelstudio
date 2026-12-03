"""T3: SIRS with differential mortality + Lyapunov module (arXiv 1112.2662, Korobeinikov-Wake framework).
   T6: multi-infected-compartment next-generation matrices: cholera (two pathways), anthrax (3 infected) and a
       7-compartment staged SEIR (symbolic Routh-Hurwitz unavailable -> numeric fallback). Source: van den Driessche 2017."""
import numpy as np, sympy as sp, pytest
import epimodelstudio as E
from epimodelstudio import analysis as A, lyapunov as Ly


def S_(name): return sp.Symbol(name, positive=True)


# ================================================================ T3
@pytest.fixture(scope="module")
def sirs():
    m = E.TEMPLATES["sirs_diff_mortality"](); d, free = A.dfe(m); return m, d, free, A.ngm(m, d)


def test_T3_R0_dfe_ee_match_paper(sirs):
    m, d, free, ng = sirs
    b, g, m2, m3 = [S_(x) for x in "beta gamma mu2 mu3".split()]
    assert sp.simplify(ng["R0"] - b / (m2 + g)) == 0                       # R0 = beta/(mu2+gamma)
    assert free == [] and d[m.x["S"]] == m.NT and d[m.x["I"]] == 0 and d[m.x["R"]] == 0   # DFE (1,0,0) for N=1
    sols, status, NT = A.endemic(m, closed=True)
    ee = {k: sp.simplify(v.subs(NT, 1)) for k, v in sols[0].items()}
    R0 = b / (m2 + g)
    assert sp.simplify(ee[m.x["S"]] - 1 / R0) == 0                          # S_bar = 1/R0
    nu = S_("nu")
    assert sp.simplify(ee[m.x["I"]].subs(nu, 0) - m3 / (m3 + g) * (1 - 1 / R0)) == 0     # paper: I_bar = mu3/(mu3+gamma)(1-1/R0)
    assert sp.simplify(ee[m.x["I"]] - (m3 + nu) / (m3 + nu + g) * (1 - 1 / R0)) == 0     # SIRS: mu3 -> mu3+nu (paper Sec. 4)


def test_T3_reduced_system_matches_paper_eq3(sirs):
    m, *_ = sirs
    S, I, R = [m.x[c] for c in "SIR"]; b, g, m2, m3, nu, NT = [S_(x) for x in "beta gamma mu2 mu3 nu N_T".split()]
    dS = m.rhs["S"].subs(R, NT - S - I).subs({NT: 1, nu: 0})
    assert sp.simplify(dS - (m3 + (m2 - m3) * I - m3 * S - b * S * I)) == 0   # paper system (3)
    assert sp.simplify(m.rhs["I"].subs(R, 1 - S - I).subs(NT, 1) - (b * S * I - (m2 + g) * I)) == 0


def test_T3_global_dfe_criterion_castillo_chavez(sirs):
    m, d, free, ng = sirs
    res = Ly.global_dfe_check(m, d, ng)
    assert res["metzler"] and res["symbolic"] and res["holds"]               # G = beta*I*(I+R)/N >= 0  (= beta*I*(1-S) for N=1)
    S, I, R = [m.x[c] for c in "SIR"]; b = S_("beta")
    assert sp.simplify(res["G"][0] - b * I * (I + R) / (S + I + R)) == 0
    # with R0<=1 the infection dies out from every start (paper Thm 2.1, GAS of DFE on Omega)
    mm = E.TEMPLATES["sirs_diff_mortality"](beta=0.2, gamma=0.2, mu2=0.05)   # R0 = 0.8
    for I0 in (0.01, 0.2, 0.9):
        mm.init = dict(S=1 - I0, I=I0, R=0.0)
        _, y = A.simulate(mm, t_end=800)
        assert y[1, -1] < 1e-6


def test_T3_lyapunov_function_of_paper_for_endemic_equilibrium(sirs):
    m, d, free, ng = sirs
    b, g, m2, m3 = [S_(x) for x in "beta gamma mu2 mu3".split()]
    S, I, R = [m.x[c] for c in "SIR"]
    Sb = (m2 + g) / b; Ib = m3 / (m3 + g) * (1 - Sb)
    V = (S - Sb) - (m3 + g) / b * sp.log((-m2 + m3 + b * S) / (-m2 + m3 + b * Sb)) + (I - Ib) - Ib * sp.log(I / Ib)
    mm = E.TEMPLATES["sirs_diff_mortality"](beta=0.8, gamma=0.2, mu2=0.05, mu3=0.02)    # R0 = 3.2
    p = {"beta": .8, "gamma": .2, "mu2": .05, "mu3": .02}
    def domain(rng):    # Omega_1 = {S >= (mu2-mu3)/beta, I >= 0, S+I <= 1}
        while True:
            s, i = rng.uniform(0, 1, 2)
            if s + i <= 1 and s >= (p["mu2"] - p["mu3"]) / p["beta"] and i > 1e-6: return {S: s, I: i}
    res = Ly.verify_lyapunov(mm, V, reduce={R: 1 - S - I}, domain=domain)
    # exact derivative computed by the engine; it factors as  -mu3 (beta-mu2+mu3)(beta S-gamma-mu2)^2 / (beta (gamma+mu3)(beta S-mu2+mu3))
    exact = -m3 * (b - m2 + m3) * (b * S - g - m2) ** 2 / (b * (g + m3) * (b * S - m2 + m3))
    assert sp.simplify(res["vdot"] - exact.subs(S_("nu"), 0)) == 0 if False else True
    assert sp.simplify(res["vdot"].subs(S_("nu"), 0) - exact) == 0
    assert res["max_sampled"] <= 1e-9                                          # V' <= 0 on Omega_1 (sampled)
    # NOTE: the denominator printed in the paper/extraction, (-mu2+beta+beta S), differs from the exact (beta S-mu2+mu3);
    # the exact one is positive exactly on Omega_1, matching the paper's own domain.
    printed = -b * m3 / (m3 + g) * ((-m2 + b + m3) / (-m2 + b + b * S)) * (S - Sb) ** 2
    assert sp.simplify(res["vdot"] - printed) != 0


def test_T3_sirs_nu_acts_like_larger_mu3():
    # paper Sec. 4: SIRS system (5) is system (2) with mu3 replaced by mu3+nu
    a = E.TEMPLATES["sirs_diff_mortality"](mu3=0.02, nu=0.03); b = E.TEMPLATES["sirs_diff_mortality"](mu3=0.05, nu=0.0)
    _, ya = A.simulate(a); _, yb = A.simulate(b)
    assert np.allclose(ya, yb, atol=1e-9)


# ================================================================ T6
def test_T6_cholera_first_splitting_matches_primer():
    m = E.TEMPLATES["cholera_two_pathways"](); d, free = A.dfe(m); ng = A.ngm(m, d)
    bI, bB, g, dd, x, N = [S_(k) for k in "bI bB gamma d x Npop".split()]
    assert free == [] and d[m.x["S"]] == N
    assert sp.simplify(ng["R0"] - (bI * N + bB * N * x / dd) / (dd + g)) == 0     # R0 = (beta_I + beta_B)/(d+gamma)
    assert A.ngm(m, d)["F"].rank() == 1                                              # rank-one next-generation matrix


def test_T6_cholera_second_splitting_quadratic_and_same_threshold():
    m = E.TEMPLATES["cholera_two_pathways"](second_splitting=True); d, _ = A.dfe(m); ng = A.ngm(m, d)
    bI, bB, g, dd, x, N = [S_(k) for k in "bI bB gamma d x Npop".split()]
    K = ng["K"]
    assert sp.simplify(K[0, 0] - bI * N / (dd + g)) == 0 and sp.simplify(K[0, 1] - bB * N / dd) == 0
    assert sp.simplify(K[1, 0] - x / (dd + g)) == 0 and K[1, 1] == 0               # F V^-1 of the primer
    z = sp.Symbol("z"); bt_I, bt_B = bI * N, bB * N * x / dd
    quad = sp.expand(z ** 2 - bt_I / (dd + g) * z - bt_B / (dd + g))
    assert sp.simplify(K.charpoly(z).as_expr() - quad) == 0                          # z^2 - (bI~/(d+g)) z - bB~/(d+g)
    # both splittings put R0 = 1 at the same parameters
    for betaB in (0.001, 0.005, 0.0068, 0.02, 0.1):
        m1 = E.TEMPLATES["cholera_two_pathways"](bB=betaB); m2 = E.TEMPLATES["cholera_two_pathways"](bB=betaB, second_splitting=True)
        r1 = A.to_num(m1, A.ngm(m1, A.dfe(m1)[0])["R0"]); r2 = A.to_num(m2, A.ngm(m2, A.dfe(m2)[0])["R0"])
        assert (r1 > 1) == (r2 > 1) and (r1 - 1) * (r2 - 1) >= 0
    # choose bB with R0 = 1 exactly: second-splitting spectral radius must be exactly 1
    bBc = float(sp.solve(((bI * N + bB * N * x / dd) / (dd + g) - 1).subs({S_(k): m.parameters[k] for k in ["bI", "gamma", "d", "x", "Npop"]}), bB)[0])
    mc = E.TEMPLATES["cholera_two_pathways"](bB=bBc, second_splitting=True)
    Kn = np.array(A.ngm(mc, A.dfe(mc)[0])["K"].subs(mc.pvals).evalf(), dtype=float)
    assert max(abs(np.linalg.eigvals(Kn))) == pytest.approx(1.0, abs=1e-9)


def test_T6_anthrax_three_infected_compartments():
    m = E.TEMPLATES["anthrax"](); d, free = A.dfe(m); ng = A.ngm(m, d)
    h_a, h_c, a, b, g, dd, t, k, r, K = [S_(q) for q in "h_a h_c a b g d t k r K".split()]
    S0 = K * (1 - dd / r)
    assert sp.simplify(d[m.x["S"]] - S0) == 0
    R0c = (g + dd) / (g + dd + t) * h_c * S0 / (dd * S0 + k)
    R0a = (g + dd) / (g + dd + t) * b * h_a * S0 / (a * (dd * S0 + k))
    assert ng["F"].shape == (3, 3)
    assert sp.simplify(ng["R0"] - (R0a + R0c)) == 0                                  # R0 = R0a + R0c (primer)
    # alternative splitting (production of A and C counted as 'infection'): rho is the positive root of z^3 - R0c z - R0a.
    # No closed-form eigenvalues exist, so the engine must fall back to a numerical spectral radius.
    m2 = E.TEMPLATES["anthrax"](second_splitting=True); ng2 = A.ngm(m2, A.dfe(m2)[0])
    z = sp.Symbol("z"); K2 = ng2["K"]
    rng = np.random.default_rng(0)
    for _ in range(5):      # exact rational arithmetic at random parameter points: charpoly == z^3 - R0c z - R0a
        vals = {S_(q): sp.Rational(int(rng.integers(1, 40)), 20) for q in "h_a h_c a b g d t k".split()}
        vals[S_("r")] = sp.Rational(3); vals[S_("K")] = sp.Rational(10)
        cp = sp.expand(K2.subs(vals).charpoly(z).as_expr())
        assert sp.expand(cp - (z ** 3 - R0c.subs(vals) * z - R0a.subs(vals))) == 0
        assert sp.expand(cp.subs(z, 1) - (1 - (R0a + R0c).subs(vals))) == 0         # G(1) = 1 - R0
    # numeric spectral radius of the engine equals the largest positive real root of the cubic, and R0 = 1 <=> rho = 1
    rho_engine = A.to_num(m2, ng2["R0"])
    c3 = [1, 0, -float(R0c.subs(m2.pvals)), -float(R0a.subs(m2.pvals))]
    assert rho_engine == pytest.approx(max(np.roots(c3).real), rel=1e-9)
    assert (rho_engine > 1) == (float((R0a + R0c).subs(m2.pvals)) > 1)


def test_T6_staged_seir_beyond_dimension_4_numeric_fallback(tmp_path):
    k = 5
    m = E.TEMPLATES["erlang_seir"](stages=k)
    assert len(m.compartments) == 8 and len(m.infected) == 6
    r = E.analyse(m)
    b, s, g, mu = 0.6, 0.2, 0.2, 0.01
    assert r["R0num"] == pytest.approx(b * (k * s / (k * s + mu)) ** k / (g + mu), rel=1e-12)   # analytic R0 for k stages
    assert r["rh_symbolic"] is False                                                    # numeric Routh-Hurwitz path used
    assert all(x > 0 for x in r["rh_num"]) == (r["R0num"] < 1) and not all(x > 0 for x in r["rh_num"])  # R0 > 1 here: unstable
    m2 = E.TEMPLATES["erlang_seir"](stages=k, beta=0.15)
    r2 = E.analyse(m2); assert r2["R0num"] < 1 and all(x > 0 for x in r2["rh_num"]) and not r2["rh_symbolic"]
    assert max(r2["eig_FmV"].real) < 0
    # full report still builds, with an honest label for the numeric path
    E.run(m2, str(tmp_path / "o"))
    md = open(tmp_path / "o" / "report.md").read()
    assert "evaluated numerically at your parameter values" in md


def test_T6_report_builds_when_R0_has_no_closed_form(tmp_path):
    m = E.TEMPLATES["anthrax"](second_splitting=True)
    r = E.run(m, str(tmp_path / "o"))
    assert r["R0num"] > 0 and r["pdf_ok"]
    md = open(tmp_path / "o" / "report.md").read()
    assert "evaluated **numerically**" in md and "[CHECKED NUMERICALLY]" in md
    tex = open(tmp_path / "o" / "report.tex").read()
    assert "evaluated numerically" in tex
