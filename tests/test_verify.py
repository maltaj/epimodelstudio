"""The verification layer must (a) pass on correct results and (b) actually catch wrong ones (fault injection)."""
import copy
import numpy as np, sympy as sp
import epimodelstudio as E
from epimodelstudio import verify as V, analysis as A
from epimodelstudio.model import Model, Flow


def _rows(r): return {x["key"]: x for x in r["verif"]["rows"]}


def test_correct_models_pass_all_checks():
    for name in ["sir_demography", "seir_demography", "sis_vaccination", "cholera_two_pathways"]:
        r = E.analyse(E.TEMPLATES[name]())
        bad = [x["key"] for x in r["verif"]["rows"] if x["status"] == V.FAIL]
        assert not bad, (name, bad)
        assert V.status(r, "R0", A.DERIVED) == A.DERIVED


def test_wrong_R0_formula_is_caught_and_downgraded():
    m = E.TEMPLATES["seir_demography"]()
    r = E.analyse(m)
    r2 = dict(r); r2["ngm"] = dict(r["ngm"]); r2["ngm"]["R0"] = r["ngm"]["R0"] * sp.Rational(11, 10)   # 10 % error
    r2["verif"] = V.run_all(m, r2)
    rows = _rows(r2)
    assert rows["R0_spectral"]["status"] == V.FAIL
    assert V.status(r2, "R0", A.DERIVED) == A.NODEC


def test_wrong_DFE_is_caught():
    m = E.TEMPLATES["sir_demography"]()
    r = E.analyse(m)
    r2 = dict(r); r2["dfe"] = dict(r["dfe"])
    S = m.x["S"]; r2["dfe"][S] = r["dfe"][S] * 2
    r2["verif"] = V.run_all(m, r2)
    assert _rows(r2)["dfe"]["status"] == V.FAIL
    assert V.status(r2, "dfe", A.DERIVED) == A.NODEC


def test_wrong_hurwitz_conditions_are_caught():
    m = E.TEMPLATES["seir_demography"]()
    r = E.analyse(m)
    r2 = dict(r); r2["dets"] = [-d for d in r["dets"]]             # claims stability exactly when it is unstable
    r2["verif"] = V.run_all(m, r2)
    assert _rows(r2)["hurwitz"]["status"] == V.FAIL


def test_wrong_endemic_equilibrium_is_caught():
    m = E.TEMPLATES["sir_demography"]()
    r = E.analyse(m)
    bad = [{k: v * sp.Rational(12, 10) for k, v in s.items()} for s in r["ee_sym"]]
    r2 = dict(r); r2["ee_sym"] = bad
    r2["verif"] = V.run_all(m, r2)
    assert _rows(r2)["endemic"]["status"] == V.FAIL


def test_negative_rate_is_refused_at_creation_and_the_simulation_check_is_a_second_line_of_defence():
    from epimodelstudio.validate import ModelError
    import pytest
    # I -> R flux gamma*(I+0.1) keeps draining I even at I = 0: the validator refuses it up front ...
    with pytest.raises(ModelError, match="can be driven negative"):
        Model("bad", ["S", "I", "R"], dict(beta=0.0, gamma=0.5),
              [Flow("S", "I", "beta*S*I", infection=True), Flow("I", "R", "gamma*(I+0.1)")],
              ["I"], dict(S=0.9, I=0.1, R=0.0), t_end=30)
    # ... and if a model with a hidden positivity problem got through, the simulation check would flag it (bypass validation to test it)
    import epimodelstudio.model as M
    old = M.post_check; M.post_check = lambda m: []
    try:
        m = Model("bad", ["S", "I", "R"], dict(beta=0.0, gamma=0.5),
                  [Flow("S", "I", "beta*S*I", infection=True), Flow("I", "R", "gamma*(I+0.1)")],
                  ["I"], dict(S=0.9, I=0.1, R=0.0), t_end=30)
    finally:
        M.post_check = old
    rows = {x["key"]: x for x in V.simulation_checks(m)[0]}
    assert rows["positivity"]["status"] == V.FAIL


def test_stiff_model_is_flagged_and_solvers_still_agree():
    m = E.TEMPLATES["seir_demography"](); m.parameters["sigma"] = 1e5; m._build()
    rows, info = V.simulation_checks(m)
    d = {x["key"]: x for x in rows}
    assert info["stiffness_ratio"] > 1e3 and "stiff" in d["stiffness"]["detail"]
    assert d["solvers"]["status"] == V.PASS


def test_closed_model_conserves_mass():
    rows = {x["key"]: x for x in V.simulation_checks(E.TEMPLATES["sir_closed"]())[0]}
    assert rows["mass"]["status"] == V.PASS and "conserved" in rows["mass"]["name"]


def test_report_contains_verification_section(tmp_path):
    r = E.run(E.TEMPLATES["sir_demography"](), str(tmp_path))
    txt = (tmp_path / "report.md").read_text()
    assert "Computational verification" in txt and "Independent integrators agree" in txt
    assert "Computational verification" in (tmp_path / "report.tex").read_text()
    assert r["pdf_ok"]


def test_sens_label_follows_r0_label():
    from epimodelstudio import analysis as A, verify as V
    ok = {"ngm": {"closed_form": True}}
    assert V.sens_label(ok) == A.DERIVED
    assert V.sens_label({"ngm": {"closed_form": False}}) == A.NUM
    assert V.sens_label({"ngm": {"closed_form": True, "multi": True}}) == A.NUM
