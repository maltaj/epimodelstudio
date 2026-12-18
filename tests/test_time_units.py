"""Rescaling a model to another time unit, and turning a data time column into model time (fitting, step 1)."""
import numpy as np
import pytest
from scipy.integrate import solve_ivp

import epimodelstudio as E
from epimodelstudio import analysis as A, fit_time as FT, units as U
from epimodelstudio.model import Model


def _day_model(name="seir_demography"):
    m = E.TEMPLATES[name]()
    m.declare(time_unit="day")
    return m


def _state_at(m, t):
    xs, fun = A.lam_rhs(m)
    y0 = [m.init[c] for c in m.compartments]
    s = solve_ivp(fun, (0, t), y0, method="LSODA", rtol=1e-10, atol=1e-12)
    return s.y[:, -1]


# ---------------------------------------------------------------------------------------------- rescale_time_unit
def test_day_to_week_converts_rates_and_horizon():
    m = _day_model()
    w = U.rescale_time_unit(m, "week")
    assert w.time_unit == "week"
    for k, v in m.parameters.items():
        assert w.parameters[k] == pytest.approx(7 * v, rel=1e-12), k            # every parameter here is a rate per time
    assert w.t_end == pytest.approx(m.t_end / 7, rel=1e-12)
    assert w.init == m.init
    assert all(i["unit"] == "1/week" for i in w.param_info.values())


def test_same_dynamics_after_rescaling():
    m = _day_model()
    w = U.rescale_time_unit(m, "week")
    np.testing.assert_allclose(_state_at(m, 28.0), _state_at(w, 4.0), rtol=1e-7, atol=1e-10)    # 28 days = 4 weeks


def test_round_trip_returns_the_original_values():
    m = _day_model()
    back = U.rescale_time_unit(U.rescale_time_unit(m, "week"), "day")
    for k, v in m.parameters.items():
        assert back.parameters[k] == pytest.approx(v, rel=1e-12), k
    assert back.t_end == pytest.approx(m.t_end, rel=1e-12)


def test_dimensionless_results_do_not_change():
    m = _day_model("sir_demography")
    w = U.rescale_time_unit(m, "week")
    assert E.analyse(w)["R0num"] == pytest.approx(E.analyse(m)["R0num"], rel=1e-10)


def test_durations_are_divided_not_multiplied():
    m = Model("duration check", ["S", "I", "R"], {"beta": 0.5, "gamma": 0.2},
              [dict(src="S", dst="I", rate="beta*S*I", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=0.99, I=0.01, R=0.0), t_end=100.0)
    m.declare(time_unit="day", pop_unit="proportion",
              param_info={"beta": dict(unit="1/day"), "gamma": dict(unit="1/day")})
    w = U.rescale_time_unit(m, "week")
    assert 1 / w.parameters["gamma"] == pytest.approx((1 / m.parameters["gamma"]) / 7)    # a 5-day infectious period is 5/7 week


def test_refused_when_the_time_unit_is_not_declared():
    with pytest.raises(U.UnitError, match="not declared"):
        U.rescale_time_unit(E.TEMPLATES["seir_demography"](), "week")


def test_refused_when_a_parameter_has_no_unit():
    m = Model("bare", ["S", "I", "R"], {"beta": 0.5, "gamma": 0.2},
              [dict(src="S", dst="I", rate="beta*S*I", infection=True), dict(src="I", dst="R", rate="gamma*I")],
              ["I"], dict(S=0.99, I=0.01, R=0.0), t_end=100.0)
    m.declare(time_unit="day")
    with pytest.raises(U.UnitError, match="no unit is declared"):
        U.rescale_time_unit(m, "week")


def test_unknown_target_unit_is_refused():
    with pytest.raises(U.UnitError, match="Unknown time unit"):
        U.rescale_time_unit(_day_model(), "fortnight")


def test_every_template_with_a_declared_unit_can_be_rescaled():
    for name in ["sir_demography", "seir_demography", "sir_closed", "cholera_codeco", "ross_macdonald", "sidarthe"]:
        m = _day_model(name)
        w = U.rescale_time_unit(m, "week")
        assert w.time_unit == "week", name


# ---------------------------------------------------------------------------------------------- data time
WEEKLY = ["2020-03-02", "2020-03-09", "2020-03-16", "2020-03-23", "2020-03-30"]


def test_weekly_dates_in_day_and_week_models():
    m = _day_model()
    t, notes = FT.elapsed_model_time(WEEKLY, m)
    assert t == pytest.approx([0, 7, 14, 21, 28]) and notes == []
    t, _ = FT.elapsed_model_time(WEEKLY, U.rescale_time_unit(m, "week"))
    assert t == pytest.approx([0, 1, 2, 3, 4])


def test_irregular_dates_keep_their_real_spacing():
    t, _ = FT.elapsed_model_time(["2020-03-02", "2020-03-09", "2020-03-30"], _day_model())
    assert t == pytest.approx([0, 7, 28])


def test_origin_can_be_another_row():
    t, _ = FT.elapsed_model_time(WEEKLY, _day_model(), origin_index=1)
    assert t == pytest.approx([-7, 0, 7, 14, 21])


def test_numbers_need_their_unit_and_it_is_not_guessed():
    with pytest.raises(U.UnitError, match="Say which unit"):
        FT.elapsed_model_time([0, 1, 2, 3], _day_model())
    t, _ = FT.elapsed_model_time([0, 1, 2, 3], _day_model(), numeric_unit="week")
    assert t == pytest.approx([0, 7, 14, 21])


def test_model_without_a_time_unit_is_refused():
    with pytest.raises(U.UnitError, match="not declared"):
        FT.elapsed_model_time(WEEKLY, E.TEMPLATES["seir_demography"]())


@pytest.mark.parametrize("bad", [["2020-03-09", "2020-03-02", "2020-03-16"], ["2020-03-02", "2020-03-02", "2020-03-09"]])
def test_times_must_strictly_increase(bad):
    with pytest.raises(U.UnitError, match="strictly increasing"):
        FT.to_days(bad)


def test_bad_inputs_are_refused_with_a_reason():
    for vals, msg in [(["2020-03-02", 5, "2020-03-09"], "mixes"), (["not a date", "2020-03-09"], "not a date"),
                      (["2020-03-02"], "At least two"), ([0, float("nan"), 2], "finite")]:
        with pytest.raises(U.UnitError, match=msg):
            FT.to_days(vals, numeric_unit="day")


def test_month_and_year_units_are_flagged_as_mean_lengths():
    _, notes = FT.to_days([0, 1, 2], numeric_unit="month")
    assert any("mean length" in n for n in notes)
    m = U.rescale_time_unit(_day_model(), "month")
    _, notes = FT.elapsed_model_time(WEEKLY, m)
    assert any("mean length" in n for n in notes)


def test_suggested_unit_follows_the_spacing():
    assert FT.suggest_time_unit(WEEKLY)["unit"] == "week"
    assert FT.suggest_time_unit(["2020-03-01", "2020-03-02", "2020-03-03", "2020-03-05"])["unit"] == "day"
    monthly = ["2020-01-31", "2020-02-29", "2020-03-31", "2020-04-30", "2020-05-31"]       # 28 to 31 day gaps
    s = FT.suggest_time_unit(monthly)
    assert s["unit"] == "month" and s["regular"]
    assert not FT.suggest_time_unit(["2020-03-02", "2020-03-09", "2020-03-30"])["regular"]
