"""Item 4: units, durations, parameter information, observations, schema v2, v1 compatibility."""
import json
import math
import os
import pytest

import epimodelstudio as E
from epimodelstudio import units as U, templates, repro, analysis as A
from epimodelstudio.model import Model, Flow
from epimodelstudio.validate import ModelError

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "v1_seir_demography")


# ------------------------------------------------------------------ unit strings
@pytest.mark.parametrize("text,tu,T,P,scale", [
    ("1/day", "day", -1, 0, 1.0),
    ("1/year", "day", -1, 0, 1 / 365.25),
    ("1/week", "year", -1, 0, 365.25 / 7),
    ("day", "hour", 1, 0, 24.0),
    ("1/(person*day)", "day", -1, -1, 1.0),
    ("person/day", "day", -1, 1, 1.0),
    ("animal/week", "day", -1, 1, 1 / 7),
    ("dimensionless", "day", 0, 0, 1.0),
    ("1/day^2", "day", -2, 0, 1.0),
    ("1/(individual^2*time)", "unspecified", -1, -2, 1.0),
    ("1/time", "unspecified", -1, 0, 1.0),
    ("1/time", "week", -1, 0, 1.0),
])
def test_unit_parsing_and_scale(text, tu, T, P, scale):
    t, p, s = U.parse_unit(text, tu)
    assert (t, p) == (T, P) and s == pytest.approx(scale, rel=1e-12)


@pytest.mark.parametrize("T,P,tu,pu,text", [
    (-1, 0, "day", "unspecified", "1/day"), (-1, 1, "day", "people", "person/day"), (-1, -1, "day", "people", "1/(person*day)"),
    (0, 0, "day", "people", "dimensionless"), (-2, 0, "week", "proportion", "1/week^2"), (1, 0, "month", "people", "month"),
    (-1, -2, "unspecified", "individuals", "1/(individual^2*time)"), (0, 1, "unspecified", "unspecified", "pop"),
])
def test_unit_string_is_canonical_and_reparses(T, P, tu, pu, text):
    assert U.unit_string(T, P, tu, pu) == text
    t, p, s = U.parse_unit(text, tu)
    assert (t, p) == (T, P) and s == pytest.approx(1.0)


@pytest.mark.parametrize("bad", ["", "   ", "1/dya", "1/(day", "1/day; import os", "__import__('os')", "().__class__", "day.real", "1/day**9",
                                 "2/day", "1/day**-x", "x" * 300, "1/0", "lambda: 1", "[1]", "1/day if 1 else 2", "day@day"])
def test_bad_unit_strings_are_refused(bad):
    with pytest.raises(U.UnitError):
        U.parse_unit(bad, "day")


def test_specific_time_unit_needs_a_declared_model_time_unit():
    with pytest.raises(U.UnitError, match="not declared"):
        U.parse_unit("1/day", "unspecified")


def test_unknown_unit_suggests_the_fix():
    with pytest.raises(U.UnitError, match="Did you mean 'day'"):
        U.parse_unit("1/dya", "day")


# ------------------------------------------------------------------ one parameter entry
def R(entry, tu="day", pu="proportion"):
    return U.resolve_parameter(entry, tu, pu)


def test_bare_number_has_no_info():
    assert R(0.25) == (0.25, None) and R(3) == (3.0, None)


def test_value_with_unit_converts_to_the_model_time_unit():
    v, info = R({"value": 0.0143, "unit": "1/year"})
    assert v == pytest.approx(0.0143 / 365.25, rel=1e-12) and info["unit"] == "1/day"
    v, info = R({"value": 2, "unit": "1/week"}, tu="day")
    assert v == pytest.approx(2 / 7) and info["entered"]["unit"] == "1/week"


def test_durations_become_rates():
    assert R({"duration": 5, "duration_unit": "day"})[0] == pytest.approx(0.2)
    assert R({"duration": 5})[0] == pytest.approx(0.2)                                    # defaults to the model's time unit
    assert R({"duration": 1, "duration_unit": "week"})[0] == pytest.approx(1 / 7)
    v, info = R({"duration": 70, "duration_unit": "year"})
    assert v == pytest.approx(1 / (70 * 365.25), rel=1e-12) and info["unit"] == "1/day"
    assert R({"duration": 4}, tu="unspecified")[0] == pytest.approx(0.25)
    with pytest.raises(U.UnitError, match="not declared"):
        R({"duration": 4, "duration_unit": "day"}, tu="unspecified")


def test_bounds_are_converted_and_duration_bounds_swap():
    _, info = R({"value": 2, "unit": "1/week", "min": 1, "max": 3})
    assert (info["min"], info["max"]) == (pytest.approx(1 / 7), pytest.approx(3 / 7))
    _, info = R({"duration": 5, "min": 4, "max": 10})                                    # shorter duration = larger rate
    assert info["min"] == pytest.approx(0.1) and info["max"] == pytest.approx(0.25)


@pytest.mark.parametrize("entry,msg", [
    ({"value": 1, "duration": 2}, "exactly one"), ({"label": "x"}, "exactly one"), ({"value": 1, "unt": "1/day"}, "did you mean 'unit'"),
    ({"value": 1, "duration_unit": "day"}, "only goes with 'duration'"), ({"duration": 3, "unit": "1/day"}, "no 'unit' field"),
    ({"duration": 0}, "greater than 0"), ({"duration": -2}, "greater than 0"), ({"value": float("nan")}, "finite"),
    ({"value": True}, "number"), ({"value": "0.5"}, "number"), ({"value": 1, "min": 5, "max": 2}, "larger than"),
    ({"duration": 3, "duration_unit": "fortnight"}, "unknown duration unit"), ({"value": 1, "label": ""}, "non-empty"),
    ({"value": 1, "label": "x" * 500}, "too long"), ({"value": 1, "unit": "1/dya"}, "Did you mean"), (True, "number"), ("0.5", "number"),
    ([1], "number or an object"), ({"duration": 5, "min": 0}, "greater than 0"),
])
def test_invalid_parameter_entries_are_refused_with_a_reason(entry, msg):
    with pytest.raises(U.UnitError, match=msg):
        R(entry)


# ------------------------------------------------------------------ unit consistency of the flows
def sir(rate="beta*S*I/N", pop="people", beta="1/time", gamma="1/time", extra=None, **over):
    info = {}
    if beta: info["beta"] = dict(unit=beta)
    if gamma: info["gamma"] = dict(unit=gamma)
    info.update(extra or {})
    return Model("t", ["S", "I", "R"], dict(beta=0.5, gamma=0.2), [Flow("S", "I", rate, infection=True), Flow("I", "R", "gamma*I")],
                 ["I"], dict(S=99.0, I=1.0, R=0.0), t_end=50, pop_unit=pop, param_info=info, **over)


def test_correct_units_pass_for_both_transmission_forms():
    assert sir().warnings == []                                                          # frequency-dependent, beta in 1/time
    assert sir("beta*S*I", beta="1/(person*time)").warnings == []                        # mass action, beta per person per time
    assert sir("beta*S*I", pop="proportion").warnings == []                              # in proportions beta is a plain rate


def test_wrong_units_are_caught_and_the_flow_is_named():
    with pytest.raises(ModelError, match=r"Flow 1.*person\^2/time.*person/time"):
        sir("beta*S*I")                                                                  # mass action but beta given as 1/time
    with pytest.raises(ModelError, match="Flow 1"):
        sir("beta*S*I/N", beta="1/(person*time)")
    with pytest.raises(ModelError, match="Flow 2"):
        sir(gamma="1/(person*time)")
    with pytest.raises(ModelError, match="argument of exp"):
        sir("beta*S*I/N*exp(beta)")
    with pytest.raises(ModelError, match="different units"):
        sir("beta*S*I/N + S")
    with pytest.raises(ModelError, match="exponent"):
        sir("S**gamma*beta*I/N")


def test_a_refused_declaration_leaves_the_model_unchanged():
    m = sir()
    with pytest.raises(ModelError):
        m.declare(param_info={"beta": dict(unit="1/(person*time)"), "gamma": dict(unit="1/time")})
    assert m.param_info["beta"]["unit"] == "1/time" and m.pop_unit == "people"


def test_partial_declarations_warn_instead_of_failing():
    m = sir("beta*S*I", beta="1/time", gamma=None)                                       # would be wrong if complete, but gamma has no unit
    assert any("not declared for ['gamma']" in w for w in m.warnings)
    assert any(w.startswith("Flow 1") and "person^2/time" in w for w in m.warnings)      # the mismatch is still reported, as a warning


def test_without_a_population_unit_only_time_is_checked():
    assert sir("beta*S*I", pop="unspecified", beta="1/time").warnings == []
    with pytest.raises(ModelError, match="Flow 2"):
        sir("beta*S*I", pop="unspecified", gamma="time")


def test_value_outside_stated_range_warns():
    m = sir(extra=dict(beta=dict(unit="1/time", min=0.6, max=0.9)))
    assert any("outside its stated range" in w for w in m.warnings)
    assert not any("outside" in w for w in sir(extra=dict(beta=dict(unit="1/time", min=0.1, max=0.9))).warnings)


def test_unknown_units_and_info_are_refused():
    with pytest.raises(ModelError, match="Unknown time unit"):
        sir(time_unit="fortnight")
    with pytest.raises(ModelError, match="Unknown population unit"):
        sir(pop="cattle")
    with pytest.raises(ModelError, match="not a parameter"):
        sir(extra=dict(zeta=dict(unit="1/time")))
    with pytest.raises(ModelError, match="not in the model's own time unit"):
        sir(time_unit="day", extra=dict(beta=dict(unit="1/year")))


# ------------------------------------------------------------------ observations
def obs(**kw):
    base = dict(name="weekly cases", quantity="new_infections", reporting_fraction=0.3, time_unit="week", unit="cases")
    base.update(kw); return [base]


def test_observations_are_validated_stored_and_fill_defaults():
    m = sir(observations=[dict(name="prevalence", quantity="I")])
    assert m.observations == [dict(name="prevalence", quantity="I", reporting_fraction=1.0, time_unit="unspecified")]
    m = sir(time_unit="day", observations=obs())
    assert m.observations[0]["reporting_fraction"] == 0.3 and any("per week" in w for w in m.warnings)


@pytest.mark.parametrize("o,msg", [
    (obs(quantity="Z"), "quantity"), (obs(reporting_fraction=0), "greater than 0"), (obs(reporting_fraction=1.5), "at most 1"),
    (obs(reporting_fraction=-0.1), "greater than 0"), (obs(name=""), "non-empty"), (obs(time_unit="fortnight"), "unknown time unit"),
    (obs(colour="red"), "unknown field"), ("cases", "list"), (["x"], "must be an object"),
    (obs() + obs(), "used twice"),
])
def test_invalid_observations_are_refused(o, msg):
    with pytest.raises(ModelError, match=msg):
        sir(observations=o)


# ------------------------------------------------------------------ the file: round trip, hashing, compatibility
def seir_dict(**over):
    d = repro.model_to_dict(templates.TEMPLATES["seir_demography"]())
    d.update(over); return d


def test_file_round_trip_keeps_what_the_researcher_wrote(tmp_path):
    d = seir_dict(time_unit="day", population_unit="proportion")
    d["parameters"] = {
        "beta": {"value": 0.6, "unit": "1/day", "label": "Transmission rate", "min": 0.3, "max": 0.9, "source": "assumed"},
        "sigma": {"duration": 5, "duration_unit": "day", "label": "Latent period"},
        "gamma": {"duration": 1, "duration_unit": "week"},
        "mu": {"value": 0.0143, "unit": "1/year"},
        "Lambda": {"value": 0.0143, "unit": "1/year"}}
    m = repro.model_from_dict(d)
    assert m.parameters["sigma"] == pytest.approx(0.2) and m.parameters["gamma"] == pytest.approx(1 / 7)
    assert m.parameters["mu"] == pytest.approx(0.0143 / 365.25)
    p = tmp_path / "m.json"; E.save_model(m, str(p))
    doc = json.load(open(p, encoding="utf-8"))
    assert doc["schema"] == "epimodel-model/2" and doc["model"]["time_unit"] == "day"
    assert doc["model"]["parameters"]["sigma"] == {"duration": 5.0, "duration_unit": "day", "label": "Latent period"}
    assert doc["model"]["parameters"]["mu"]["unit"] == "1/year"
    m2 = E.load_model(str(p))
    assert m2.warnings == m.warnings and m2.hash == m.hash and m2.parameters == m.parameters
    assert repro.model_to_dict(m2) == repro.model_to_dict(m)


def test_declared_units_give_the_right_r0():
    """Durations and unit conversions land on the textbook formula: R0 = beta*sigma / ((sigma+mu)(gamma+mu))."""
    d = seir_dict(time_unit="day", population_unit="proportion")
    d["parameters"] = {"beta": {"value": 0.6, "unit": "1/day"}, "sigma": {"duration": 5}, "gamma": {"duration": 5},
                       "mu": {"duration": 70, "duration_unit": "year"}, "Lambda": {"duration": 70, "duration_unit": "year"}}
    m = repro.model_from_dict(d)
    dd, _ = A.dfe(m); ng = A.ngm(m, dd)
    mu = 1 / (70 * 365.25)
    assert A.to_num(m, ng["R0"]) == pytest.approx(0.6 * 0.2 / ((0.2 + mu) * (0.2 + mu)), rel=1e-12)


def test_a_model_without_unit_information_is_written_exactly_as_in_v1():
    m = E.TEMPLATES["sir_closed"]()
    m.param_info.clear(); m.pop_unit = "unspecified"
    d = repro.model_to_dict(m)
    assert set(d) == {"name", "compartments", "parameters", "flows", "infected", "init", "t_end", "sweep", "positions"}
    assert all(isinstance(v, float) for v in d["parameters"].values())


def test_hash_covers_units_but_not_labels_bounds_sources_observations_or_layout():
    base = seir_dict(time_unit="day", population_unit="proportion")
    base["parameters"] = {k: {"value": v, "unit": "1/day"} for k, v in templates.TEMPLATES["seir_demography"]().parameters.items()}
    h0 = repro.model_hash(base)
    def h(mut):
        d = json.loads(json.dumps(base)); mut(d); return repro.model_hash(d)
    assert h(lambda d: d["parameters"]["beta"].update(label="Beta", source="a paper", min=0.1, max=2.0)) == h0
    assert h(lambda d: d.update(observations=[dict(name="c", quantity="I")])) == h0
    assert h(lambda d: d.update(positions={"S": [0, 0]})) == h0
    assert h(lambda d: d.update(time_unit="week")) != h0                                   # same numbers, different meaning
    assert h(lambda d: d["parameters"]["beta"].update(unit="1/week")) != h0
    assert h(lambda d: d["parameters"]["beta"].update(value=0.7)) != h0
    # a model with no unit information keeps its v1 hash
    assert repro.model_hash(repro.model_to_dict(E.load_model(os.path.join(FIX, "model.json")))) == \
        json.load(open(os.path.join(FIX, "model.json"), encoding="utf-8"))["hash"]


def test_v1_file_loads_with_a_notice_and_a_valid_hash():
    m = E.load_model(os.path.join(FIX, "model.json"))
    assert any("older format without units" in w for w in m.warnings)
    assert not any("edited after" in w for w in m.warnings)
    assert m.time_unit == "unspecified" and m.parameters["beta"] == 0.6


def test_v1_run_folder_still_reproduces():
    res = repro.reproduce(FIX)
    assert res["status"] == "REPRODUCED" and res["same_model"] and res["same_digest"]


def test_unknown_schema_and_edited_files_are_flagged(tmp_path):
    p = tmp_path / "m.json"; E.save_model(E.TEMPLATES["sir_closed"](), str(p))
    doc = json.load(open(p, encoding="utf-8"))
    doc2 = dict(doc, schema="epimodel-model/9"); q = tmp_path / "x.json"; json.dump(doc2, open(q, "w", encoding="utf-8"))
    with pytest.raises(ModelError, match="Unknown model file format"):
        E.load_model(str(q))
    doc["model"]["parameters"]["beta"] = 0.9; json.dump(doc, open(q, "w", encoding="utf-8"))
    assert any("edited after" in w for w in E.load_model(str(q)).warnings)


def test_bad_parameter_entry_in_a_file_names_the_parameter(tmp_path):
    d = seir_dict(time_unit="day"); d["parameters"]["gamma"] = {"duration": 5, "unit": "1/day"}
    with pytest.raises(ModelError, match="Parameter 'gamma'"):
        repro.model_from_dict(d)


def test_changing_a_parameter_after_loading_never_writes_stale_entered_values():
    d = seir_dict(time_unit="day"); d["parameters"]["sigma"] = {"duration": 5, "duration_unit": "day"}
    m = repro.model_from_dict(d)
    m.parameters["sigma"] = 0.5
    assert repro.model_to_dict(m)["parameters"]["sigma"] == {"value": 0.5, "unit": "1/day"}


# ------------------------------------------------------------------ templates and CLI
def test_every_template_declares_units_and_names_and_passes_the_unit_check():
    for name, make in templates.TEMPLATES.items():
        m = make()
        assert m.pop_unit != "unspecified" or name in ("cholera_two_pathways", "anthrax"), name
        for k in m.parameters:
            assert m.param_info[k]["unit"] and m.param_info[k]["label"], (name, k)
        assert not any("nit" in w and "declared" in w for w in m.warnings), (name, m.warnings)
        assert not any("do not add up" in w for w in m.warnings)


def test_cli_template_writes_the_new_format(tmp_path):
    from epimodelstudio.__main__ import main
    p = tmp_path / "m.json"
    assert main(["template", "tb_reinfection", str(p)]) == 0
    doc = json.load(open(p, encoding="utf-8"))
    assert doc["schema"] == "epimodel-model/2" and doc["model"]["population_unit"] == "people"
    assert doc["model"]["parameters"]["Lambda"]["unit"] == "person/time"
    assert E.load_model(str(p)).hash == E.TEMPLATES["tb_reinfection"]().hash


# ------------------------------------------------------------------ reports show units
def test_reports_show_units_and_unit_aware_wording(tmp_path):
    d = seir_dict(time_unit="day", population_unit="proportion")
    d["parameters"] = {"beta": {"value": 0.6, "unit": "1/day", "label": "Transmission rate"}, "sigma": {"duration": 5, "label": "Latent period"},
                       "gamma": {"duration": 5}, "mu": {"duration": 70, "duration_unit": "year"}, "Lambda": {"duration": 70, "duration_unit": "year"}}
    m = repro.model_from_dict(d)
    out = tmp_path / "run"; r = E.run(m, str(out))
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "| Parameter | Meaning | Value | Unit | As entered | Range | Source |" in md and "5 days (duration)" in md and "| 1/day |" in md
    assert "per day" in md and "days while the infection is rare" in md
    tex = (out / "report.tex").read_text(encoding="utf-8")
    assert "Time unit: \\textbf{day}" in tex and "As entered / range / source" in tex and "5 days (duration)" in tex
    rec = json.load(open(out / "run_record.json", encoding="utf-8"))
    assert rec["model"]["time_unit"] == "day" and rec["model"]["population_unit"] == "proportion"
    assert r["pdf_ok"] in (True, False)
    # and the same model without a declared unit uses the neutral wording
    m0 = E.TEMPLATES["seir_demography"]()
    md0 = E.run(m0, str(tmp_path / "run0")) and (tmp_path / "run0" / "report.md").read_text(encoding="utf-8")
    assert "per unit time" in md0 and "time units while the infection is rare" in md0
