"""T19 Ebola, community / hospital / burial: Legrand, Grais, Boelle, Valleron & Flahault, Epidemiology and Infection 135(4):610-621 (2007).

The paper's simulations are stochastic. Read through automatic text extraction (minus signs and arrows garbled). Table 2 gives eight transitions (S, E, I, H, F, R):
  S->E (bI I + bH H + bF F) S/N, E->I a E, I->H c_h h1 I, H->F c_dh d2 H, F->R c_f F, I->R c_i (1-h1)(1-d1) I, I->F d1 (1-h1) c_d I, H->R c_ih (1-d2) H.
R0 = R0I + R0H + R0F by the next-generation method, with D = c_h h1 + c_d (1-h1) d1 + c_i (1-h1)(1-d1):
  R0I = bI/D, R0H = c_h h1 /(c_dh d2 + c_ih (1-d2)) * bH/D, R0F = d bF / c_f (the paper's simplified burial term; d = overall fatality ratio).
Printed (Table 4, rates per week): DRC 1995 R0 2.7 = 0.5 + 0.4 + 1.8; Uganda 2000 R0 2.7 = 2.6 + 0.01 + 0.1; CFR 81% and 53%.
"""
import numpy as np
import pytest
import epimodelstudio as E
from epimodelstudio import analysis as A

NAME = "ebola_legrand"
DRC = dict()
UGANDA = dict(a=1 / 12, c_h=1 / 4.2, c_d=1 / 8, c_i=1 / 10, c_f=1 / 2, c_dh=1 / (8 - 4.2), c_ih=1 / (10 - 4.2), h1=0.65, d1=0.47, d2=0.42,
              bI=3.532 / 7, bH=0.012 / 7, bF=0.462 / 7, N0=470000.0)


@pytest.fixture(autouse=True)
def generous_time_budgets(monkeypatch):
    from epimodelstudio import settings as ST
    monkeypatch.setitem(ST.TIMEOUTS, "r0_eigenvalues_s", 300)
    monkeypatch.setitem(ST.TIMEOUTS, "hurwitz_symbolic_s", 300)


def rhs(P, N, s):
    S, E_, I, H, F, R = s
    lam = (P["bI"] * I + P["bH"] * H + P["bF"] * F) * S / N
    to_H, I_F, I_R = P["c_h"] * P["h1"] * I, P["d1"] * (1 - P["h1"]) * P["c_d"] * I, P["c_i"] * (1 - P["h1"]) * (1 - P["d1"]) * I
    H_F, H_R, F_R = P["c_dh"] * P["d2"] * H, P["c_ih"] * (1 - P["d2"]) * H, P["c_f"] * F
    return np.array([-lam, lam - P["a"] * E_, P["a"] * E_ - to_H - I_F - I_R, to_H - H_F - H_R, I_F + H_F - F_R, I_R + H_R + F_R])


def pieces(P):
    D = P["c_h"] * P["h1"] + P["c_d"] * (1 - P["h1"]) * P["d1"] + P["c_i"] * (1 - P["h1"]) * (1 - P["d1"])
    hosp = P["c_dh"] * P["d2"] + P["c_ih"] * (1 - P["d2"])
    pHF = P["c_dh"] * P["d2"] / hosp
    pF = (P["c_d"] * P["d1"] * (1 - P["h1"]) + P["c_h"] * P["h1"] * pHF) / D          # probability that a case ends as an unburied body
    return dict(D=D, R0I=P["bI"] / D, R0H=P["c_h"] * P["h1"] / hosp * P["bH"] / D, R0F_exact=P["bF"] / P["c_f"] * pF, pF=pF)


def full(kw):
    m = E.TEMPLATES[NAME](**kw); return m, dict(m.parameters), kw.get("N0", 200000.0)


@pytest.mark.parametrize("kw", [DRC, UGANDA, dict(h1=0.2, d2=0.5, bF=0.3)])
def test_T19_vector_field_equals_table_2_transitions_and_conserves_the_population(kw):
    m, P, N = full(kw); names, f = A.lam_rhs(m)
    assert [str(n) for n in names] == ["S", "E", "I", "H", "F", "R"]
    rng = np.random.default_rng(5)
    for _ in range(5):
        s = rng.uniform(1, 1000, 6); got = np.array(f(0, s), float)
        assert np.allclose(got, rhs(P, s.sum(), s), rtol=1e-11, atol=1e-11) and abs(got.sum()) < 1e-9


@pytest.mark.parametrize("kw,printed", [(DRC, (2.7, 0.5, 0.4, 1.8)), (UGANDA, (2.7, 2.6, 0.01, 0.1))])
def test_T19_R0_and_its_three_settings_reproduce_the_printed_values(kw, printed):
    m, P, N = full(kw); q = pieces(P)
    d, free = A.dfe(m); ng = A.ngm(m, d); R0 = float(A.to_num(m, ng["R0"]))
    assert R0 == pytest.approx(q["R0I"] + q["R0H"] + q["R0F_exact"], rel=1e-10)      # at the starting disease-free state S/N = 1 (the index cases are not counted)
    paper_burial = P["bF"] / P["c_f"] * (0.81 if not kw else 0.53)                                    # the paper's d * bF / c_f with the printed fatality
    tot, i_, h_, f_ = printed
    assert abs(q["R0I"] - i_) < 0.06 and abs(q["R0H"] - h_) < 0.06 and abs(paper_burial - f_) < 0.06
    assert abs(q["R0I"] + q["R0H"] + paper_burial - tot) < 0.06


def test_T19_implied_fatality_matches_the_printed_ratios_and_the_simplified_burial_term_is_close():
    for kw, cfr in ((DRC, 0.81), (UGANDA, 0.53)):
        m, P, N = full(kw); q = pieces(P)
        assert abs(q["pF"] - cfr) < 0.01
        simple = P["bF"] / P["c_f"] * cfr
        assert abs(simple - q["R0F_exact"]) / q["R0F_exact"] < 0.02


def test_T19_next_generation_matrix_by_hand_agrees():
    m, P, N = full(DRC)
    # infected order E, I, H, F; new infections enter E
    Fm = np.zeros((4, 4)); Fm[0] = [0, P["bI"], P["bH"], P["bF"]]
    out_I = P["c_h"] * P["h1"] + P["c_d"] * (1 - P["h1"]) * P["d1"] + P["c_i"] * (1 - P["h1"]) * (1 - P["d1"])
    V = np.array([[P["a"], 0, 0, 0], [-P["a"], out_I, 0, 0], [0, -P["c_h"] * P["h1"], P["c_dh"] * P["d2"] + P["c_ih"] * (1 - P["d2"]), 0],
                  [0, -P["c_d"] * P["d1"] * (1 - P["h1"]), -P["c_dh"] * P["d2"], P["c_f"]]])
    R0 = max(abs(np.linalg.eigvals(Fm @ np.linalg.inv(V))))
    q = pieces(P); assert R0 == pytest.approx(q["R0I"] + q["R0H"] + q["R0F_exact"], rel=1e-12)


def test_T19_control_measures_scale_the_reproduction_number_as_the_paper_describes():
    base_m, P, N = full(DRC); q = pieces(P)
    cut = E.TEMPLATES[NAME](bH=0.0, bF=0.0, bI=P["bI"] * 0.12)                   # hospital and burial transmission removed, community reduced to 12%
    d, _ = A.dfe(cut); R0 = float(A.to_num(cut, A.ngm(cut, d)["R0"]))
    assert R0 == pytest.approx(0.12 * q["R0I"], rel=1e-10) and R0 < 1


def test_T19_epidemic_runs_to_a_final_size_and_report_is_proved_where_it_should_be(tmp_path):
    from epimodelstudio import report as R
    m = E.TEMPLATES[NAME](); t, Y = A.simulate(m, t_end=600, n=200)
    assert abs(Y[:, -1].sum() - 200000) < 1e-3 and Y[1:5, -1].sum() < 1                # everyone is susceptible or removed at the end
    assert Y[5, -1] > 0.5 * 200000
    w = A.well_posedness(m); assert w["status"] == A.DERIVED and "declared range of the fraction" in w["text"]
    R.run(m, str(tmp_path))
    text = open(tmp_path / "report.md", encoding="utf-8").read()
    assert "Automatic cross-checks: 12 of 12 passed" in text


@pytest.mark.parametrize("name", sorted(E.TEMPLATES))
def test_T19_a_proved_positivity_statement_holds_numerically_on_every_face(name):
    """Safety net for the proof routine: whenever well-posedness is DERIVED, the vector field is >= 0 on each face x_i = 0 at random states."""
    m = E.TEMPLATES[name](); w = A.well_posedness(m)
    if w["status"] != A.DERIVED:
        pytest.skip("not proved")
    names, f = A.lam_rhs(m); rng = np.random.default_rng(11)
    for i, c in enumerate(m.compartments):
        for _ in range(40):
            s = rng.uniform(0, 1, len(names)) * rng.choice([1, 10, 1000], len(names)); s[i] = 0.0
            assert f(0, s)[i] >= -1e-9 * (1 + abs(s).max()), (name, c)
