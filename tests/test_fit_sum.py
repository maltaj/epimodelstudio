"""A series that measures the sum of several compartments (cases = I + R + D), fitting step 'sum of compartments'."""
import numpy as np
import pytest
from scipy.integrate import solve_ivp

from epimodelstudio import fit_data as FD, fit_obs as FO, fit_opt as OPT
from epimodelstudio.model import Model

DAYS = list(range(0, 41, 4))
DATES = [f"2020-03-{1 + d:02d}" if d < 31 else f"2020-04-{d - 30:02d}" for d in DAYS]
BETA, GAMMA, F = 0.45, 0.2, 0.3


def sird(beta=BETA):
    m = Model("SIRD", ["S", "I", "R", "D"], {"beta": beta, "gamma": GAMMA, "f": F},
              [dict(src="S", dst="I", rate="beta*S*I/N", infection=True), dict(src="I", dst="R", rate="(1-f)*gamma*I"),
               dict(src="I", dst="D", rate="f*gamma*I")], ["I"], dict(S=9990.0, I=10.0, R=0.0, D=0.0), t_end=60.0)
    m.declare(time_unit="day", pop_unit="people", param_info={"beta": dict(unit="1/day"), "gamma": dict(unit="1/day"), "f": dict(unit="dimensionless")})
    return m


def truth(beta=BETA, times=DAYS):
    def f(t, y):
        S, I, R, D = y
        return [-beta * S * I / 10000, beta * S * I / 10000 - GAMMA * I, (1 - F) * GAMMA * I, F * GAMMA * I]
    s = solve_ivp(f, (0, max(times)), [9990.0, 10.0, 0.0, 0.0], t_eval=times, rtol=1e-11, atol=1e-11, method="LSODA")
    return s.y


def dataset(values, quantity="I+R+D"):
    rows = "\n".join(f"{d},{v}" for d, v in zip(DATES, values))
    return FD.load_csv(f"date,cases\n{rows}\n", {"time": "date", "series": [{"column": "cases", "quantity": quantity}]}, "day")


SPEC = dict(series=[dict(name="cases", noise="poisson")])


def sum_data(beta=BETA):
    y = truth(beta)
    return np.round(y[1] + y[2] + y[3])


def test_the_prediction_is_the_sum_of_the_three_compartments():
    y = truth()
    ll = FO.Likelihood(sird(), dataset(sum_data()), SPEC)
    p = ll.predict()["cases"]
    np.testing.assert_allclose(p, y[1] + y[2] + y[3], rtol=1e-6)
    assert not np.allclose(p, y[1], rtol=0.05)          # not the first part alone
    assert not np.allclose(p, y[3], rtol=0.05)          # not the last part alone


def test_the_smooth_curve_agrees_with_the_prediction_at_the_data_times():
    ll = FO.Likelihood(sird(), dataset(sum_data()), SPEC)
    cur = ll.curve(n=len(DAYS))
    np.testing.assert_allclose(cur["series"]["cases"], ll.predict()["cases"], rtol=1e-5)


def test_a_single_compartment_still_reads_as_before():
    y = truth()
    ll = FO.Likelihood(sird(), dataset(np.round(y[1]), "I"), SPEC)
    np.testing.assert_allclose(ll.predict()["cases"], y[1], rtol=1e-6)
    assert "the number in compartment I" in ll.reading()[0]["text"]


def test_the_reading_says_which_compartments_are_added():
    ll = FO.Likelihood(sird(), dataset(sum_data()), SPEC)
    text = ll.reading()[0]["text"]
    assert "the sum of the compartments I, R and D" in text and "snapshot" in text


@pytest.mark.parametrize("q", ["I+X", "I+I", "I++R", "+I", "I+", "S + Q", "I+R+new_infections"])
def test_a_sum_that_is_not_made_of_different_compartments_is_refused(q):
    with pytest.raises(FD.DataError) as e:
        FO.Likelihood(sird(), dataset(sum_data(), q), SPEC)
    assert "sum of different compartments" in str(e.value)


def test_spaces_around_the_plus_are_allowed_and_the_parts_are_found():
    assert FD.stock_parts("I + R+D", ["S", "I", "R", "D"]) == ["I", "R", "D"]
    assert FD.stock_parts("I", ["S", "I", "R", "D"]) == ["I"]
    assert FD.stock_parts("R+I", ["S", "I", "R", "D"]) == ["R", "I"]
    assert FD.stock_parts("I+Q", ["S", "I", "R", "D"]) is None and FD.stock_parts(5, ["I"]) is None


def test_the_fit_recovers_beta_from_a_sum_and_beats_the_wrong_reading():
    y = truth()
    ll = FO.Likelihood(sird(), dataset(sum_data()), SPEC)
    r = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=4, seed=1))
    assert r.status == "complete" and r.theta["beta"] == pytest.approx(BETA, abs=0.01)
    assert all(c["status"] == "pass" for c in r.checks), r.checks
    wrong = FO.Likelihood(sird(), dataset(sum_data(), "I"), SPEC)           # the same numbers read as I alone
    rw = OPT.fit(wrong, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=4, seed=1))
    assert r.loglik > rw.loglik + 10.0


def test_the_sum_is_part_of_the_data_checksum_so_a_changed_reading_is_a_different_dataset():
    a, b = dataset(sum_data()), dataset(sum_data(), "I+R")
    assert a.to_dict()["series"][0]["quantity"] == "I+R+D"
    assert a.to_dict() != b.to_dict()


def test_the_record_round_trip_keeps_the_sum():
    d = dataset(sum_data())
    d2 = FD.Dataset.from_dict(d.to_dict())
    ll = FO.Likelihood(sird(), d2, SPEC)
    np.testing.assert_allclose(ll.predict()["cases"], truth()[1:].sum(axis=0), rtol=1e-6)
