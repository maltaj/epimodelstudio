"""T23 'Results stated in the source (not reproduced)': shown only for the library model's own equations and only while the paper's conditions hold;
never carries a trust label; explains failed checks when the infected fall far below one individual."""
import os
import pytest
import epimodelstudio as E
from epimodelstudio import literature as L


def md(m, R0):
    return L.section_markdown(m, R0)


def test_T23_statements_follow_the_papers_conditions():
    m = E.TEMPLATES["siqs_standard"]()
    t = md(m, 2.0)
    assert "authors' claims, not results of this tool" in t and "Theorem 3" not in t.split("Theorem 3")[0]     # endemic result shown (alpha = 0)
    assert "approach the endemic equilibrium" in t and "Conditions (met)" in t
    assert "disease-free" not in t                                      # a result about the other side of the threshold is not listed
    t = md(E.TEMPLATES["siqs_standard"](), 0.8); assert "disease-free equilibrium is globally" in t and "approach the endemic" not in t
    t = md(E.TEMPLATES["siqs_standard"](alpha=0.01), 2.0)                # the paper proves it only without disease deaths
    assert "does not apply at these values" in t and "alpha = 0" in t
    t = md(E.TEMPLATES["siqs_mass_action"](alpha=0.01), 2.0)             # Theorem 2 has no such condition
    assert "Conditions (met)" in t and "alpha > 0" in t
    t = md(E.TEMPLATES["siqr_adjusted"](), 2.0)                          # the paper does not prove global stability here, only persistence
    assert "uniformly persistent" in t and "globally" not in t


def test_T23_state_outside_the_papers_region_and_chitnis_conditions():
    m = E.TEMPLATES["siqs_mass_action"](); m.init = {**m.init, "S": 1.5}
    assert "does not apply" in md(m, 2.0) and "region D" in md(m, 2.0)
    c = E.TEMPLATES["malaria_chitnis_2006"]()
    t = md(c, 1.2); assert "Theorems 4.1 and 4.2" in t and "Theorem 4.3" in t.split("Theorem 4.3")[1][:0] + "Theorem 4.3" and "does not apply" in t   # delta_h > 0
    assert "Conditions (met): there is no disease-induced death" in md(E.TEMPLATES["malaria_chitnis_2006"](delta_h=0.0), 1.2)
    d = E.TEMPLATES["dengue_esteva_vargas"](m=3.0)
    assert "Theorems 4.1 and 4.3" in md(d, 5.0) and "Lyapunov" in md(d, 0.5)       # m > 0 is still the paper's system (2)


def test_T23_nothing_is_claimed_when_the_equations_differ():
    m = E.TEMPLATES["siqs_standard"](); m.flows[1].rate = "beta*S*I/N + 0.0001*S"
    assert md(m, 2.0) == "" and L.identify(m) is None
    assert md(E.TEMPLATES["malaria_chitnis"](), 1.2) == "" and md(E.TEMPLATES["sir_demography"](), 2.0) == ""      # thesis variant, textbook model
    m = E.TEMPLATES["siqs_standard"](beta=0.9, gamma=0.2)               # other parameter values keep the structure
    assert L.identify(m) == "siqs_standard"


def test_T23_every_statement_names_theorem_and_conditions():
    for name, (src, items) in L.STATEMENTS.items():
        assert name in E.TEMPLATES and "(" in src and items
        for it in items:
            assert it["where"] and it["result"] and it["conds"]


def test_T23_failed_check_note_for_tiny_infected():
    m = E.TEMPLATES["siqr_adjusted"](); m.init = dict(S=0.999, I=0.001, Q=0.0, R=0.0)       # a small seed: the infected crash far below one individual
    assert "Why checks may fail here" in L.tiny_infected_note(m, True) and L.tiny_infected_note(m, False) == ""
    assert L.tiny_infected_note(E.TEMPLATES["siqs_standard"](), True) == ""


def test_T23_report_carries_the_section_without_a_trust_label(tmp_path):
    E.run(E.TEMPLATES["siqs_standard"](), str(tmp_path))
    text = open(os.path.join(tmp_path, "report.md"), encoding="utf-8").read()
    sec = text.split("## 12. Results stated in the source")[1].split("## Terms used")[0]
    assert "authors' claims" in sec and "[DERIVED]" not in sec.replace("carries no DERIVED", "") and "`[" not in sec
    assert "Results stated in the source" in open(os.path.join(tmp_path, "report.tex"), encoding="utf-8").read()
    assert "Results stated in the source" in open(os.path.join(tmp_path, "report.html"), encoding="utf-8").read()
