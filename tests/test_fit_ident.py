"""Local identifiability test (fitting, step 7a): known confounded and identified cases, direction, design, noise parameters, reproducibility."""
import json

import numpy as np
import pytest

from epimodelstudio import fit_data as FD, fit_ident as ID, fit_obs as FO, fit_opt as OPT
from epimodelstudio.model import Model
import test_fit_profile as T


def product_model():
    m = Model("SIR product", ["S", "I", "R"], {"b1": 0.5, "b2": 1.6, "gamma": 0.2},
              [dict(src="S", dst="I", rate="b1*b2*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=99990.0, I=10.0, R=0.0), t_end=200.0)
    m.declare(time_unit="day", pop_unit="people", param_info={"b1": dict(unit="1/day"), "b2": dict(unit="1"), "gamma": dict(unit="1/day")})
    return m


def decay_model():
    m = Model("decay", ["A", "B", "C", "D"], {"k": 0.1, "beta": 0.3},
              [dict(src="A", dst="B", rate="k*A"), dict(src="C", dst="D", rate="beta*C*D/N", infection=True)],
              ["D"], dict(A=1000.0, B=0.0, C=900.0, D=100.0), t_end=100.0)                      # A decays on its own; C and D only satisfy the model rules
    m.declare(time_unit="day", pop_unit="people", param_info={"k": dict(unit="1/day"), "beta": dict(unit="1/day")})
    return m


def decay_data(n=8):
    rows = "\n".join(f"{d},{int(400 * np.exp(-0.1 * 7 * i))}" for i, d in enumerate(T.DATES[:n]))
    return FD.load_csv(f"date,a\n{rows}\n", {"time": "date", "series": [{"column": "a", "quantity": "A"}]})


RHO = dict(fit=True, min=0.05, max=1.0, start=0.4)
S_INC = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=0.4)])
S_RHO = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=RHO)])
P_BETA = {"beta": dict(min=0.05, max=3, start=1)}
P_BG = {"beta": dict(min=0.05, max=3, start=1), "gamma": dict(min=0.05, max=1, start=0.3)}


def run(model, data, spec, settings, **kw):
    ll = FO.Likelihood(model, data, spec)
    frees, _ = OPT.clean_settings(settings, ll)
    return ll, frees, ID.identify(ll, frees, **kw)


def test_a_rate_split_into_two_fitted_factors_is_confounded_and_the_group_is_named():
    _, frees, r = run(product_model(), T.DATA, S_INC, dict(parameters={"b1": dict(min=0.05, max=3, start=0.5), "b2": dict(min=0.5, max=3, start=1.6)}), n_points=6)
    assert r.verdict == "CONFOUNDED" and r.deficiency == 1 and r.label == "CHECKED NUMERICALLY"
    assert all(p.deficiency == 1 and p.ratio < 1e-5 for p in r.points)
    d = r.points[0].directions[0]
    assert {x["key"] for x in d} == {"b1", "b2"} and d[0]["loading"] * d[1]["loading"] < 0         # raising one while lowering the other keeps b1*b2
    assert "b1 and b2" in r.describe() and "cannot be separated" in r.describe()


def test_a_single_rate_with_incidence_counts_is_identified():
    _, _, r = run(T.sir_model(), T.DATA, S_INC, dict(parameters=P_BETA), n_points=6)
    assert r.verdict == "NO EXACT CONFOUNDING FOUND" and r.deficiency == 0
    assert all(p.rank == 1 and p.ratio == pytest.approx(1.0) for p in r.points)


def test_transmission_and_recovery_rates_are_separated_by_incidence_data():
    _, _, r = run(T.sir_model(), T.DATA, S_INC, dict(parameters=P_BG), n_points=6)
    assert r.verdict == "NO EXACT CONFOUNDING FOUND" and all(p.rank == 2 for p in r.points)
    assert 1e-4 < r.weakest_ratio_min < 0.5 and "weakest direction" in r.describe()


def test_a_reporting_fraction_and_the_initial_value_it_multiplies_are_confounded():
    spec = dict(series=[dict(name="a", noise="gaussian", sigma=5.0, reporting_fraction=RHO)])
    _, _, r = run(decay_model(), decay_data(), spec, dict(initial={"A": dict(min=100, max=5000, start=800)}), n_points=6)
    assert r.verdict == "CONFOUNDED" and r.deficiency == 1
    assert {x["key"] for x in r.points[0].directions[0]} == {"init:A", "a:reporting_fraction"}
    assert [c["status"] for c in r.checks] == ["pass"] * 3


def test_fewer_expected_values_than_fitted_quantities_is_reported_as_confounded():
    data = T.synth(T.SPEC, n=2)
    _, _, r = run(T.sir_model(), data, S_RHO, dict(parameters=P_BG), n_points=5)
    assert r.verdict == "CONFOUNDED" and r.deficiency >= 1
    assert any("expected values and 3 fitted quantities" in n for n in r.notes)


def test_noise_parameters_are_left_out_and_said_so():
    spec = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=dict(fit=True, min=0.001, max=1.0, start=0.05), reporting_fraction=0.4)])
    _, frees, r = run(T.sir_model(), T.DATA, spec, dict(parameters=P_BETA), n_points=4)
    assert len(frees) == 2 and [f.key for f in r.tested] == ["beta"] and any("cases:dispersion" in n for n in r.notes)
    with pytest.raises(OPT.FitError, match="None of the fitted quantities"):
        ID.identify(FO.Likelihood(T.sir_model(), T.DATA, spec), [f for f in frees if f.key.endswith("dispersion")], n_points=2)


def test_the_test_runs_at_the_fitted_values_of_a_real_fit_and_the_record_is_plain_data():
    fit = OPT.fit(FO.Likelihood(T.sir_model(), T.DATA, S_INC), dict(parameters=P_BG, n_starts=3, seed=1))
    r = ID.identify_fit(fit, n_points=4)
    assert r.estimate is not None and r.points[0].rank == 2 and r.verdict == "NO EXACT CONFOUNDING FOUND"
    d = json.loads(json.dumps(r.to_dict()))
    assert d["label"] == "CHECKED NUMERICALLY" and d["points"][0]["where"] == "estimate" and d["n_random"] == 4 and d["tolerance"] == ID.IDENT["tol"]
    assert [c["status"] for c in r.checks] == ["pass"] * 3


def test_results_are_reproducible_and_depend_on_the_seed():
    ll, frees, a = run(T.sir_model(), T.DATA, S_INC, dict(parameters=P_BG), n_points=4, seed=5)
    b = ID.identify(ll, frees, n_points=4, seed=5)
    c = ID.identify(ll, frees, n_points=4, seed=6)
    assert [p.z for p in a.points] == [p.z for p in b.points] and [p.z for p in a.points] != [p.z for p in c.points]


def test_an_estimate_at_a_bound_is_tested_slightly_inside_it_and_said_so():
    ll = FO.Likelihood(T.sir_model(), T.DATA, S_INC)
    frees, _ = OPT.clean_settings(dict(parameters=P_BETA), ll)
    r = ID.identify(ll, frees, theta={"beta": 3.0}, n_points=2)
    assert any("within" in n and "of a bound" in n for n in r.notes) and r.points[0].z[0] == pytest.approx(1 - ID.IDENT["edge"])


def test_cancel_and_time_budget_stop_the_random_points_and_keep_what_was_done():
    ll, frees, _ = run(T.sir_model(), T.DATA, S_INC, dict(parameters=P_BETA), n_points=1)
    calls = []
    r = ID.identify(ll, frees, theta={"beta": 0.4}, n_points=6, cancel=lambda: len(calls) >= 2, progress=lambda p: calls.append(p))
    assert r.status == "stopped: cancelled" and r.n_random == 2 and r.estimate is not None
    r = ID.identify(ll, frees, n_points=6, time_budget_s=0.0)
    assert r.status.startswith("stopped: time budget") and r.verdict == "NOT RUN" and r.describe() == "Not run."


def test_bad_arguments_are_refused_in_plain_words():
    ll = FO.Likelihood(T.sir_model(), T.DATA, S_INC)
    frees, _ = OPT.clean_settings(dict(parameters=P_BETA), ll)
    with pytest.raises(OPT.FitError, match="n_points"):
        ID.identify(ll, frees, n_points=-1)
    with pytest.raises(OPT.FitError, match="seed"):
        ID.identify(ll, frees, seed="a")


def test_the_weakest_direction_names_only_the_confounded_pair_when_a_third_quantity_is_identified():
    settings = dict(parameters={"b1": dict(min=0.05, max=3, start=0.5), "b2": dict(min=0.5, max=3, start=1.6), "gamma": dict(min=0.05, max=1, start=0.3)})
    _, _, r = run(product_model(), T.DATA, S_INC, settings, theta={"b1": 0.5, "b2": 1.6, "gamma": 0.2}, n_points=3)
    assert r.verdict == "CONFOUNDED" and r.deficiency == 1
    assert {x["key"] for x in r.estimate.weakest["direction"]} == {"b1", "b2"} and {x["key"] for x in r.estimate.directions[0]} == {"b1", "b2"}
    w = r.estimate.weakest["direction"]
    assert w[0]["loading"] * w[1]["loading"] < 0                                    # the unchanged combination raises one while lowering the other; the strongest direction raises both


def test_a_result_confounded_at_only_some_points_is_labelled_so():
    from types import SimpleNamespace
    ll = SimpleNamespace(predict=lambda t: {"x": np.array([1.0, 2.0])})
    f = [OPT.Free("a", "parameter", 0.1, 1.0, 0.5, "linear"), OPT.Free("b", "parameter", 0.1, 1.0, 0.5, "linear")]
    mk = lambda d: ID.IdentPoint([0.5, 0.5], 1e-8 if d else 0.5, [1.0, 0.0], 2 - d, d, dict(ratio=0.5, direction=[]), [[dict(key="a", loading=1.0), dict(key="b", loading=-1.0)]] * d)
    r = ID.IdentResult(ll, f, [mk(0), mk(1), mk(0)], ["random"] * 3, [0.0] * 3, [], None, 3, 3, False, 0.0)
    assert r.verdict == "CONFOUNDED AT SOME POINTS" and r.deficiency == 1 and "confounded at 1 of 3" in r.describe()
    r = ID.IdentResult(ll, f, [mk(1), mk(1), mk(1)], ["random"] * 3, [0.0] * 3, [], None, 3, 3, False, 0.0)
    assert r.verdict == "CONFOUNDED"
