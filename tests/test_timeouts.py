"""The symbolic Routh-Hurwitz step has a time limit; when it runs out the result falls back to the numeric method and is labelled so."""
import pytest
from epimodelstudio import templates, report, settings as ST, analysis as A
from epimodelstudio.summary import summary


def test_hurwitz_timeout_falls_back_to_numeric_with_honest_label(monkeypatch):
    m = templates.TEMPLATES["seir_demography"]()
    base = report.analyse(m)                                       # symbolic path
    assert base["rh_symbolic"] and base["rh_reason"] is None
    monkeypatch.setitem(ST.TIMEOUTS, "hurwitz_symbolic_s", 1e-6)   # force the limit to expire
    fb = report.analyse(templates.TEMPLATES["seir_demography"]())
    assert not fb["rh_symbolic"] and fb["rh_reason"] == "time limit"
    # same verdict and numbers, weaker label
    assert fb["R0num"] == pytest.approx(base["R0num"], rel=1e-12)
    assert [round(x, 6) for x in fb["rh_num"]] == [round(x, 6) for x in base["rh_num"]]
    lab = {row[0]: row[2] for row in summary(m, fb)}
    assert lab["Disease-free equilibrium"] == A.NUM
    assert {row[0]: row[2] for row in summary(m, base)}["Disease-free equilibrium"] == A.DERIVED
    from epimodelstudio import repro
    md = report.build_markdown(m, {**fb, "record": repro.run_record(m, fb)}, {}, ".")
    assert "exceeded its time limit" in md


def test_sensitivity_has_a_time_limit_and_falls_back_to_numbers(monkeypatch):
    """0.11.2: the symbolic sensitivity step is bounded; without a result in time the indices are finite differences, labelled numerically."""
    import epimodelstudio as E
    from epimodelstudio import repro
    from epimodelstudio import analysis as A, verify as V
    monkeypatch.setitem(ST.TIMEOUTS, "sensitivity_s", 1e-6)
    m = E.TEMPLATES["sir_demography"](); r = E.analyse(m)
    assert any(x["step"] == "sensitivity" for x in r["limits_hit"])
    assert r["sens"] and all(str(v[0]) == "\\text{(numeric)}" for v in r["sens"].values())
    assert V.sens_label(r) == A.NUM
    rec = repro.run_record(m, r)
    assert any(x["step"] == "sensitivity" for x in rec["limits_reached"])


def test_sensitivity_symbolic_when_time_allows():
    import epimodelstudio as E
    from epimodelstudio import repro
    from epimodelstudio import analysis as A, verify as V
    m = E.TEMPLATES["sir_demography"](); r = E.analyse(m)
    assert not any(x["step"] == "sensitivity" for x in r["limits_hit"])
    assert all(str(v[0]) != "\\text{(numeric)}" for v in r["sens"].values())
    assert V.sens_label(r) == A.DERIVED


def test_endemic_limit_is_read_when_the_step_runs(monkeypatch):
    """0.11.2: the endemic time limit was frozen at import; changing the setting now takes effect."""
    import epimodelstudio as E
    from epimodelstudio import repro
    from epimodelstudio import analysis as A
    monkeypatch.setitem(ST.TIMEOUTS, "endemic_solve_s", 1e-6)
    m = E.TEMPLATES["sir_demography"](); A.LIMITS_HIT.clear()
    sols, status, _ = A.endemic(m, A.well_posedness(m)["closed"])
    assert status == A.NODEC and sols == []
    assert {x["step"] for x in A.LIMITS_HIT} == {"endemic elimination", "endemic solve"}
