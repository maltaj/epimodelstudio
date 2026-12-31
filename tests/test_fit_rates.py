"""Fitted rates stated per day (record, report and interface text)."""
import json
import math

import pytest

from epimodelstudio import fit_record as FR, fit_report as RP
from epimodelstudio.model import Model


def model(unit="day"):
    m = Model("SIR", ["S", "I", "R"], {"beta": 0.4, "gamma": 0.2, "mu": 0.001},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I"), dict(src="R", dst="S", rate="mu*R")],
              ["I"], dict(S=990.0, I=10.0, R=0.0), t_end=100.0)
    m.declare(time_unit=unit, pop_unit="people", param_info={"beta": dict(unit=f"1/{unit}"), "gamma": dict(unit=f"1/{unit}"), "mu": dict(unit=f"1/{unit}")})
    return m


EST = dict(beta=0.5, gamma=0.25, mu=0.01)
IV = dict(gamma=dict(lower=0.2, upper=0.5, lower_open=False, upper_open=False), mu=dict(lower=0.0, upper=0.05, lower_open=True, upper_open=False))


def test_rates_per_day_for_a_model_in_days():
    rows = {r["key"]: r for r in FR.rates_per_day(model(), EST, IV)}
    g = rows["gamma"]
    assert g["per_day"] == 0.25 and g["lower_per_day"] == 0.2 and g["leaves"] == "I"
    assert g["mean_days"] == pytest.approx(4.0) and g["mean_days_lower"] == pytest.approx(2.0) and g["mean_days_upper"] == pytest.approx(5.0)
    assert "mean_days" not in rows["beta"] and rows["beta"]["has_interval"] is False       # a transmission rate is not a leaving rate
    assert rows["mu"]["interval_open"] is True and rows["mu"]["lower_per_day"] is None and rows["mu"]["leaves"] == "R"


def test_a_model_in_weeks_is_converted_to_per_day():
    rows = {r["key"]: r for r in FR.rates_per_day(model("week"), EST, IV)}
    assert rows["gamma"]["per_day"] == pytest.approx(0.25 / 7) and rows["gamma"]["estimate"] == 0.25 and rows["gamma"]["model_time_unit"] == "week"
    assert rows["gamma"]["mean_days"] == pytest.approx(28.0)                                  # 4 weeks
    assert rows["gamma"]["lower_per_day"] == pytest.approx(0.2 / 7) and rows["gamma"]["mean_days_lower"] == pytest.approx(14.0)


def test_nothing_without_a_declared_time_unit_or_unit_and_other_quantities_are_left_out():
    m = Model("SIR", ["S", "I", "R"], {"beta": 0.4, "gamma": 0.2},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="gamma*I")], ["I"], dict(S=990.0, I=10.0, R=0.0), t_end=100.0)
    assert FR.rates_per_day(m, dict(beta=0.5, gamma=0.25), {}) == []                            # no time unit declared
    m.declare(time_unit="day", pop_unit="people", param_info={"gamma": dict(unit="1/day")})
    assert [r["key"] for r in FR.rates_per_day(m, {"beta": 0.5, "gamma": 0.25, "init:I": 10.0, "cases:reporting_fraction": 0.4}, {})] == ["gamma"]


def test_a_unit_that_is_not_a_rate_is_left_out():
    m = model()
    m.param_info = {"beta": dict(unit="dimensionless"), "gamma": dict(unit="1/day"), "mu": dict(unit="day")}        # a model that passed the unit check cannot have these, a hand-edited one can
    assert [r["key"] for r in FR.rates_per_day(m, EST, {})] == ["gamma"]


def test_the_report_sentences():
    rec = dict(level=0.95, rates=FR.rates_per_day(model("week"), EST, IV))
    lines = RP.rate_lines(rec)
    assert lines[1].startswith("gamma = 0.03571 per day (0.25 per week, the model's own unit), 95 % interval 0.02857 to 0.07143; mean time before leaving I by this route 28 days (14 to 35)")
    assert "interval not determined" in lines[2] and RP.rate_lines({}) == []
