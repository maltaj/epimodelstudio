"""Literature tests T8-T10 (second batch): saturated incidence, Ross-Macdonald host-vector, nonlinear incidence with Hopf.

T8  SIRS with saturated incidence and disease death. Source: "SIRS epidemic model with saturated incidence rate and
    disease-inflicted mortality", Nonlinear Analysis: Modelling and Control (Vilnius), system (1): R0 = beta*b/(mu*(mu+c+alpha))
    independent of a; I* = mu(mu+gamma)(mu+c+alpha)(R0-1) / ((beta+a)(mu+gamma)(mu+c+alpha) - beta*gamma*alpha),
    S* = (mu+c+alpha)(1+a I*)/beta, R* = alpha I*/(mu+gamma).
    DISCREPANCY: the printed denominator has (beta + a); solving the equilibrium equations by hand (see test) gives (beta + a*mu).
    The two agree only for mu = 1, so the printed formula is a typo/extraction slip. The engine agrees with the corrected form.
T9  Ross-Macdonald model. Source: Iiyambo (2017), Int. Sci. Technol. J. Namibia 10:158-171, system (1): R0 = a^2 b c m/(r mu),
    x* = (R0-1)/(R0+ac/mu), y* = (R0-1)/(R0+abm/r). The paper's R0 counts two generations (host -> vector -> host); the
    next-generation matrix gives the one-generation value sqrt(R0).
T10 SIRS with incidence kappa I^2 S/(1+alpha I^2). Source: Tang, Huang, Ruan & Zhang, SIAM J. Appl. Math. 69 (2008) 621-639,
    model (1.2): rescaled p = alpha(delta+nu)/kappa, A = N0 sqrt(kappa/(delta+nu)), m = (delta+gamma)/(delta+nu), q = gamma/(delta+nu);
    endemic I+- = (A +- sqrt(A^2 - 4m(mp+q+1)))/(2(mp+q+1)), R = q I; Hopf at A_c^2 = (mq+2m-1-q+2m^2p)^2/((m-1)(mp+p+1)).
    (I re-checked the printed formulas independently: equilibrium residual 1e-16 and eigenvalues cross the imaginary axis at A_c.)
"""
import numpy as np, sympy as sp
import epimodelstudio as E
from epimodelstudio import analysis as A


def S_(n): return sp.Symbol(n, positive=True)


# ------------------------------------------------------------------ T8
def test_T8_saturated_incidence_R0_and_endemic_formulas():
    m = E.TEMPLATES["sirs_saturated_incidence"]()
    d, free = A.dfe(m); ng = A.ngm(m, d)
    b, mu, be, a, c, al, ga = [S_(x) for x in "b mu beta a c alpha gamma".split()]
    assert free == [] and sp.simplify(d[m.x["S"]] - b / mu) == 0
    R0 = b * be / (mu * (mu + c + al))
    assert sp.simplify(ng["R0"] - R0) == 0 and a not in ng["R0"].free_symbols          # independent of the saturation a
    sols, status, _ = A.endemic(m, closed=False)
    assert status == A.DERIVED and len(sols) == 1
    s = sols[0]
    printed = mu * (mu + ga) * (mu + c + al) * (R0 - 1) / ((be + a) * (mu + ga) * (mu + c + al) - be * ga * al)
    Istar = mu * (mu + ga) * (mu + c + al) * (R0 - 1) / ((be + a * mu) * (mu + ga) * (mu + c + al) - be * ga * al)
    assert sp.simplify(s[m.x["I"]] - Istar) == 0                     # engine = hand derivation (beta + a*mu)
    assert sp.simplify((printed - Istar).subs(mu, 1)) == 0           # printed formula coincides only when mu = 1 ...
    assert sp.simplify(printed - Istar) != 0                         # ... and is otherwise not an equilibrium
    rhs = [m.rhs[k].subs({m.x["I"]: printed, m.x["S"]: (mu + c + al) * (1 + a * printed) / be, m.x["R"]: al * printed / (mu + ga)}) for k in "SIR"]
    num = {b: 2.0, mu: .1, be: .05, a: .5, c: .1, al: .3, ga: .2}
    assert max(abs(float(e.subs(num))) for e in rhs) > 1e-3          # printed version leaves a non-zero vector field
    assert sp.simplify(s[m.x["S"]] - (mu + c + al) * (1 + a * Istar) / be) == 0
    assert sp.simplify(s[m.x["R"]] - al * Istar / (mu + ga)) == 0


def test_T8_threshold_behaviour_and_global_stability_evidence():
    for mult, persists in [(0.8, False), (1.6, True)]:
        m = E.TEMPLATES["sirs_saturated_incidence"]()
        m.parameters["beta"] *= mult * (m.parameters["mu"] * (m.parameters["mu"] + m.parameters["c"] + m.parameters["alpha"]) / (m.parameters["b"] * m.parameters["beta"]))
        _, y = A.simulate(m, t_end=3000)
        assert (y[1, -1] > 1e-4) == persists


# ------------------------------------------------------------------ T9
def test_T9_ross_macdonald_R0_is_sqrt_of_papers_two_generation_R0():
    m = E.TEMPLATES["ross_macdonald"]()
    assert [(str(s), w) for s, w in m.laws] == [("N_T1", {"Sh": 1, "Ih": 1}), ("N_T2", {"Sv": 1, "Iv": 1})]   # hosts, vectors
    d, free = A.dfe(m); ng = A.ngm(m, d)
    assert free == []                                                      # both populations pinned by their own totals
    a, b, c, mm, r, mu = [S_(x) for x in "a b c m r mu".split()]
    N1, N2 = S_("N_T1"), S_("N_T2")
    R0_paper = a**2 * b * c * mm / (r * mu)                                # N_h = N_v = 1
    val = sp.simplify((ng["R0"] ** 2).subs({N1: 1, N2: 1}) - R0_paper)
    assert val == 0
    # same threshold: sqrt(R0) < 1 <=> R0 < 1
    for scale in (0.5, 2.0):
        mod = E.TEMPLATES["ross_macdonald"](r=0.05 * scale)
        R = A.to_num(mod, ng["R0"].subs({N1: 1, N2: 1}))
        assert (R > 1) == (R**2 * 0 + (0.3**2 * 0.3 * 0.3 * 5 / (0.05 * scale * 0.1)) > 1)


def test_T9_ross_macdonald_endemic_equilibrium_matches_paper():
    m = E.TEMPLATES["ross_macdonald"]()
    sols, status, _ = A.endemic(m, closed=True)
    assert status == A.DERIVED and len(sols) == 1
    a, b, c, mm, r, mu = [S_(x) for x in "a b c m r mu".split()]
    N1, N2 = S_("N_T1"), S_("N_T2")
    s = {k: sp.simplify(v.subs({N1: 1, N2: 1})) for k, v in sols[0].items()}
    R0 = a**2 * b * c * mm / (r * mu)
    x = (R0 - 1) / (R0 + a * c / mu); y = (R0 - 1) / (R0 + a * b * mm / r)
    assert sp.simplify(s[m.x["Ih"]] - x) == 0 and sp.simplify(s[m.x["Iv"]] - y) == 0
    assert sp.simplify(s[m.x["Sh"]] - (1 - x)) == 0 and sp.simplify(s[m.x["Sv"]] - (1 - y)) == 0
    # and the simulation converges to it
    num = {a: .3, b: .3, c: .3, mm: 5, r: .05, mu: .1}
    _, yy = A.simulate(m, t_end=4000)
    assert abs(yy[1, -1] - float(x.subs(num))) < 1e-6 and abs(yy[3, -1] - float(y.subs(num))) < 1e-6


def test_T9_report_runs_for_two_conserved_populations(tmp_path):
    r = E.run(E.TEMPLATES["ross_macdonald"](), str(tmp_path))
    assert not r["verif"]["failed"] and r["pdf_ok"]


# ------------------------------------------------------------------ T10
def _hopf_setup(dl=0.05, nu=0.05, ga=1.5, ka=1.0, al=1.0):
    s = dl + nu; m_ = (dl + ga) / s; q = ga / s; p = al * s / ka
    Ac = np.sqrt((m_ * q + 2 * m_ - 1 - q + 2 * m_**2 * p) ** 2 / ((m_ - 1) * (m_ * p + p + 1)))
    return dict(s=s, m=m_, q=q, p=p, Ac=Ac, dl=dl, nu=nu, ga=ga, ka=ka, al=al)


def _model_at(h, A_):
    N0 = A_ * np.sqrt(h["s"] / h["ka"])
    return E.TEMPLATES["sirs_nonlinear_hopf"](b=h["dl"] * N0, delta=h["dl"], kappa=h["ka"], alpha=h["al"], gamma=h["ga"], nu=h["nu"])


def test_T10_R0_is_zero_for_nonlinear_incidence():
    m = E.TEMPLATES["sirs_nonlinear_hopf"]()
    d, _ = A.dfe(m); ng = A.ngm(m, d)
    assert ng["R0"] == 0 and ng.get("zero")


def test_T10_endemic_equilibria_match_paper():
    h = _hopf_setup(); Ac = h["Ac"]
    for fac in (0.9, 1.0, 1.1):
        A_ = fac * Ac; m = _model_at(h, A_)
        sols, status, _ = A.endemic(m, closed=False)
        assert status == A.DERIVED and len(sols) == 2
        got = sorted(float(s[m.x["I"]].subs(m.pvals)) for s in sols)
        root = np.sqrt(A_**2 - 4 * h["m"] * (h["m"] * h["p"] + h["q"] + 1))
        want = sorted(((A_ - root) / (2 * (h["m"] * h["p"] + h["q"] + 1)), (A_ + root) / (2 * (h["m"] * h["p"] + h["q"] + 1))))
        sc = np.sqrt(h["s"] / h["ka"])                                     # rescaled -> original units
        assert np.allclose(got, [w * sc for w in want], rtol=1e-9)


def test_T10_stability_changes_at_papers_Hopf_value():
    h = _hopf_setup()
    for fac, stable in [(0.97, False), (1.03, True)]:
        m = _model_at(h, fac * h["Ac"])
        sols, _, _ = A.endemic(m, closed=False)
        top = A.endemic_stability(m, sols)[0]                              # E+, the larger endemic state
        assert top["stable"] == stable and top["oscillatory"]
    # eigenvalues at A_c: a purely imaginary pair
    m = _model_at(h, h["Ac"]); sols, _, _ = A.endemic(m, closed=False)
    ev = A.endemic_stability(m, sols)[0]["eig"]
    pair = ev[np.abs(ev.imag) > 1e-6]
    assert np.max(np.abs(pair.real)) < 1e-8 and abs(pair[0].imag - 0.72144841) < 1e-6


def test_T10_hopf_scan_finds_the_papers_critical_value():
    h = _hopf_setup(); m = _model_at(h, 1.05 * h["Ac"])
    sols, _, _ = A.endemic(m, closed=False)
    bc = h["dl"] * h["Ac"] * np.sqrt(h["s"] / h["ka"])                     # b = delta * N0, N0 = A_c sqrt((delta+nu)/kappa)
    found = A.hopf_scan(m, sols, "b", 0.8 * bc, 1.2 * bc, n=60)
    assert len(found) == 1 and abs(found[0]["value"] - bc) < 1e-6 * bc
    assert found[0]["direction"] == "unstable->stable" and abs(found[0]["frequency"] - 0.72144841) < 1e-5


def test_T10_trajectories_return_to_E_plus_above_Hopf_and_leave_it_below():
    """Dynamical meaning of the crossing. (Whether the bifurcating cycle is stable needs the paper's first Lyapunov coefficient,
    whose printed formula could not be recovered cleanly, so the cycle's direction is deliberately NOT asserted here.)"""
    h = _hopf_setup(); out = {}
    for fac in (0.97, 1.03):
        m = _model_at(h, fac * h["Ac"]); sols, _, _ = A.endemic(m, closed=False)
        pt = A.endemic_stability(m, sols)[0]["point"]
        m.init = dict(S=pt[0] * 1.02, I=pt[1] * 1.02, R=pt[2])
        t, y = A.simulate(m, t_end=1500)
        out[fac] = np.max(np.abs(y[:, -1] - pt) / pt)
    assert out[1.03] < 1e-6          # stable focus: the perturbation decays back to E+
    assert out[0.97] > 0.1           # unstable focus: the perturbation does not return


def test_T10_report_flags_hopf_and_R0_zero(tmp_path):
    h = _hopf_setup(); m = _model_at(h, 1.05 * h["Ac"]); m.sweep = "b"
    r = E.run(m, str(tmp_path))
    md = (tmp_path / "report.md").read_text()
    assert "Hopf candidate" in md and "R_0 = 0" in md and "## Summary" in md
    assert len(r["hopf"]) == 1 and not r["verif"]["failed"]
