"""Edge cases and bad input: the engine must refuse or warn, never silently analyse something it cannot interpret."""
import numpy as np, pytest
import epimodelstudio as E
from epimodelstudio import analysis as A
from epimodelstudio.model import Model, Flow
from epimodelstudio.validate import ModelError

SIR = dict(compartments=["S", "I", "R"], parameters=dict(beta=0.5, gamma=0.2),
           flows=[Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "R", "gamma*I")],
           infected=["I"], init=dict(S=0.99, I=0.01, R=0.0))


def make(**over):
    d = {**{k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in SIR.items()}, **over}
    return Model("t", d["compartments"], d["parameters"], d["flows"], d["infected"], d["init"], t_end=d.get("t_end", 100.0))


def test_baseline_model_is_valid_and_warning_free():
    assert make().warnings == []


@pytest.mark.parametrize("over,fragment", [
    (dict(compartments=[]), "no compartments"),
    (dict(compartments=["S", "S", "I"], init=dict(S=1, I=0)), "Duplicate"),
    (dict(compartments=["S", "I", "1R"], init=dict(S=1, I=0, **{"1R": 0})), "not a valid name"),
    (dict(compartments=["S", "I", "N"], init=dict(S=1, I=0, N=0)), "reserved"),
    (dict(parameters=dict(beta=-0.5, gamma=0.2)), "negative"),
    (dict(parameters=dict(beta=float("nan"), gamma=0.2)), "finite"),
    (dict(parameters=dict(beta="fast", gamma=0.2)), "must be a number"),
    (dict(parameters=dict(S=1.0, beta=0.5, gamma=0.2)), "both as a compartment and as a parameter"),
    (dict(flows=[]), "no flows"),
    (dict(flows=[Flow("S", "S", "beta*S*I/N", infection=True)]), "same compartment"),
    (dict(flows=[Flow(None, None, "beta", infection=True)]), "both ends are outside"),
    (dict(flows=[Flow("S", "X", "beta*S*I/N", infection=True)]), "unknown compartment 'X'"),
    (dict(flows=[Flow("S", "I", "beta*S**I/", infection=True)]), "cannot be read"),
    (dict(flows=[Flow("S", "I", "", infection=True)]), "empty"),
    (dict(infected=[]), "No infected compartments"),
    (dict(infected=["Z"]), "not one of the compartments"),
    (dict(infected=["I", "I"]), "duplicates"),
    (dict(init=dict(S=1.0, I=0.01)), "missing"),
    (dict(init=dict(S=1.0, I=0.01, R=0.0, Z=1)), "unknown compartments"),
    (dict(init=dict(S=-1.0, I=0.01, R=0.0)), "non-negative"),
    (dict(init=dict(S=0.0, I=0.0, R=0.0)), "All initial values are zero"),
    (dict(t_end=-5), "t_end"),
])
def test_invalid_models_are_refused_with_a_clear_message(over, fragment):
    with pytest.raises(ModelError, match=fragment):
        make(**over)


def test_model_error_is_a_value_error():
    assert issubclass(ModelError, ValueError)


def test_constant_outflow_that_can_make_a_compartment_negative_is_refused():
    with pytest.raises(ModelError, match="I can be driven negative"):
        make(flows=[Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "R", "gamma*(I+0.1)")])


def test_rate_undefined_at_zero_is_refused():
    with pytest.raises(ModelError, match="undefined when I = 0"):
        make(flows=[Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "R", "gamma/I")])


def test_negative_flux_at_baseline_parameters_is_refused():
    with pytest.raises(ModelError, match="negative for some positive states"):
        make(flows=[Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "R", "gamma*I*(0.1-R)")])


def test_missing_infection_flag_is_refused_with_advice():
    with pytest.raises(ModelError, match="infection=True"):
        make(flows=[Flow("S", "I", "beta*S*I/N"), Flow("I", "R", "gamma*I")])


def _warn(**over): return " | ".join(make(**over).warnings)


def test_warning_unused_parameter_typo():
    w = _warn(parameters=dict(beta=0.5, gamma=0.2, gama=0.2))
    assert "never used" in w and "gama" in w


def test_warning_zero_valued_parameter_disables_a_flow():
    assert "zero at your parameter values" in _warn(parameters=dict(beta=0.5, gamma=0.0))


def test_warning_infected_compartment_with_no_outflow():
    w = _warn(flows=[Flow("S", "I", "beta*S*I/N", infection=True)], parameters=dict(beta=0.5, gamma=0.2))
    assert "no outflow" in w


def test_warning_isolated_compartment():
    w = _warn(compartments=["S", "I", "R", "X"], init=dict(S=.99, I=.01, R=0, X=0))
    assert "not connected to anything" in w


def test_warning_infection_flow_not_into_infected_compartment():
    w = _warn(flows=[Flow("S", "R", "beta*S*I/N", infection=True), Flow("I", "R", "gamma*I")])
    assert "R0 ignores it" in w


def test_warning_no_infection_seed():
    assert "start at 0" in _warn(init=dict(S=1.0, I=0.0, R=0.0))


def test_warning_births_without_deaths():
    w = _warn(flows=[Flow(None, "S", "0.1"), Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "R", "gamma*I")])
    assert "grows without bound" in w


def test_warning_deaths_without_births():
    w = _warn(flows=[Flow("S", None, "0.1*S"), Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "R", "gamma*I")])
    assert "dies out" in w


def test_zero_infection_rate_gives_R0_zero_not_an_error():
    m = make(parameters=dict(beta=0.0, gamma=0.2))
    d, _ = A.dfe(m); ng = A.ngm(m, d)
    assert A.to_num(m, ng["R0"]) == 0 and any("zero at your parameter values" in w for w in m.warnings)


def test_model_without_disease_free_state_gives_readable_error_not_a_wrong_answer():
    # logistic-free growth of S with no loss: no equilibrium exists
    m = Model("grow", ["S", "I"], dict(b=1.0, beta=0.5, gamma=0.2),
              [Flow(None, "S", "b"), Flow("S", "I", "beta*S*I", infection=True), Flow("I", None, "gamma*I")],
              ["I"], dict(S=1.0, I=0.1))
    with pytest.raises(ModelError, match="No disease-free equilibrium exists"):
        A.dfe(m)


def test_multiple_disease_free_equilibria_are_reported_and_the_nontrivial_one_is_used():
    m = E.TEMPLATES["anthrax"]()
    d, _ = A.dfe(m)
    assert any("disease-free equilibria exist" in n for n in m.dfe_notes)
    assert any(v != 0 for k, v in d.items() if str(k) == "S")


def test_all_shipped_templates_validate():
    for name, f in E.TEMPLATES.items():
        m = f()
        assert isinstance(m.warnings, list)


def test_report_lists_model_warnings(tmp_path):
    m = make(parameters=dict(beta=0.5, gamma=0.2, gama=0.2))
    E.run(m, str(tmp_path))
    md = (tmp_path / "report.md").read_text()
    assert "Model checks" in md and "gama" in md
    assert "Model checks" in (tmp_path / "report.tex").read_text()
