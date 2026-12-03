"""Item 2: outcome measures (early growth/doubling time, peak, total infections, herd-immunity threshold), against closed-form results."""
import copy
import numpy as np
import pytest
from scipy.optimize import brentq

from epimodelstudio import templates, report, metrics as MT, analysis as A
from epimodelstudio.model import Model, Flow


def _run(name, **kw):
    m = templates.TEMPLATES[name](**kw)
    r = report.analyse(m)
    return m, r, r["metrics"]["by_key"]


@pytest.fixture(scope="module")
def sir_closed():
    return _run("sir_closed")


@pytest.fixture(scope="module")
def sir_dem():
    return _run("sir_demography")


@pytest.fixture(scope="module")
def seir_dem():
    return _run("seir_demography")


# ---------------------------------------------------------------- closed-form agreement
def test_closed_sir_final_size_matches_the_final_size_relation(sir_closed):
    m, r, k = sir_closed
    N0 = sum(m.init.values()); s0 = m.init["S"] / N0
    R0 = m.parameters["beta"] / m.parameters["gamma"]       # basic number for N=1 (the engine's R0num is the control number at S(0))
    # with R(0)=0: s_inf = s0 * exp(-R0 * (1 - s_inf))
    s_inf = brentq(lambda s: s - s0 * np.exp(-R0 * (1 - s)), 1e-12, s0 - 1e-12)
    assert m.init["R"] == 0
    assert k["attack"]["finished"] and k["attack"]["closed"]
    # the simulation stops at t_end with a few infections left (below the 0.1%-of-peak "finished" threshold), hence 1e-5 not machine precision
    assert k["attack"]["per_capita"] == pytest.approx(s0 - s_inf, rel=1e-5)
    assert k["attack"]["label"] == A.NUM


def test_closed_sir_peak_matches_the_closed_form(sir_closed):
    m, r, k = sir_closed
    N0 = sum(m.init.values()); s0, i0 = m.init["S"] / N0, m.init["I"] / N0
    R0 = m.parameters["beta"] / m.parameters["gamma"]
    imax = i0 + s0 - (1 / R0) * (1 + np.log(R0 * s0))
    assert k["peak"]["interior"]
    assert k["peak"]["value"] / N0 == pytest.approx(imax, rel=1e-6)
    # peak occurs when S = N/R0
    t = k["peak"]["time"]
    from epimodelstudio.analysis import simulate
    tt, y = simulate(m, n=4001)
    j = int(np.argmin(abs(tt - t)))
    assert y[0][j] / N0 == pytest.approx(1 / R0, rel=2e-3)


def test_growth_rate_sir_with_demography(sir_dem):
    m, r, k = sir_dem
    p = m.parameters
    expected = p["beta"] - (p["gamma"] + p["mu"])
    assert k["growth"]["rate"] == pytest.approx(expected, rel=1e-9)
    assert k["growth"]["doubling"] == pytest.approx(np.log(2) / expected, rel=1e-9)
    assert k["growth"]["label"] == A.NUM and all(c["status"] == "pass" for c in k["growth"]["checks"])


def test_growth_rate_seir_is_the_root_of_the_characteristic_equation(seir_dem):
    m, r, k = seir_dem
    p = m.parameters
    b, s, g, mu = p["beta"], p["sigma"], p["gamma"], p["mu"]
    expected = (-(s + g + 2 * mu) + np.sqrt((s - g) ** 2 + 4 * b * s)) / 2
    assert k["growth"]["rate"] == pytest.approx(expected, rel=1e-9)
    assert any(c["status"] == "pass" for c in k["growth"]["checks"])


def test_herd_immunity_threshold_matches_closed_form(sir_dem, seir_dem):
    m, r, k = sir_dem
    p = m.parameters
    assert k["hit"]["value"] == pytest.approx(1 - (p["gamma"] + p["mu"]) / p["beta"], rel=1e-9)
    assert k["hit"]["label"] == A.DERIVED and k["hit"]["pool"] == "S"
    m2, r2, k2 = seir_dem
    assert k2["hit"]["value"] == pytest.approx(1 - 1 / r2["R0num"], rel=1e-12)


def _closed_with_immunity(q, beta=0.5, gamma=0.2, i0=1e-4):
    """Closed SIR where a fraction q of the susceptibles starts immune."""
    N = 1.0 - i0
    return Model("immune", ["S", "I", "R"], dict(beta=beta, gamma=gamma),
                 [Flow("S", "I", "beta*S*I/N", infection=True), Flow("I", "R", "gamma*I")],
                 ["I"], dict(S=(1 - q) * N, I=i0, R=q * N), t_end=200)


def test_threshold_behaves_as_claimed_in_simulation():
    """Just above q_c the outbreak never grows; just below it, it does. This is a simulation check of the threshold itself."""
    qc = 1 - 0.2 / 0.5
    above = report.analyse(_closed_with_immunity(qc * 1.05) )["metrics"]["by_key"]["peak"]
    below = report.analyse(_closed_with_immunity(qc * 0.90) )["metrics"]["by_key"]["peak"]
    assert not above["interior"]
    assert below["interior"] and below["value"] > 10 * 1e-4


# ---------------------------------------------------------------- conditions and honest refusals
def test_threshold_refused_when_two_susceptible_groups():
    m, r, k = _run("ross_macdonald")
    assert k["hit"]["label"] == A.NODEC and "more than one" in k["hit"]["text"]


def test_threshold_refused_when_r0_is_zero():
    m, r, k = _run("sirs_nonlinear_hopf")
    assert k["hit"]["label"] == A.NODEC and "R_0=0" in k["hit"]["text"]


def test_below_threshold_model_reports_decline_and_no_immunity_needed():
    m, r, k = _run("sir_closed", beta=0.1)
    assert r["R0num"] < 1
    assert k["growth"]["rate"] < 0 and k["growth"]["doubling"] is None
    assert "No early growth" in k["growth"]["text"]
    assert not k["peak"]["interior"] and "declines" in k["peak"]["text"]
    assert k["hit"]["value"] == 0 and "no immunisation is needed" in k["hit"]["text"]


def test_running_total_is_not_called_a_final_size(sir_dem):
    m, r, k = sir_dem
    assert not k["attack"]["finished"] and "running total" in k["attack"]["text"]
    assert "Final" not in k["attack"]["name"]


def test_saturated_incidence_threshold_is_available_and_consistent():
    m, r, k = _run("sirs_saturated_incidence")
    assert k["hit"]["label"] in (A.DERIVED, A.NUM)
    assert k["hit"]["value"] == pytest.approx(max(0.0, 1 - 1 / r["R0num"]), rel=1e-12)


# ---------------------------------------------------------------- fault injection: wrong answers are caught and downgraded
def test_wrong_growth_rate_is_caught(sir_dem):
    m, r, _ = sir_dem
    bad = dict(r); bad["ngm"] = {**r["ngm"], "F": r["ngm"]["F"] * 1.5}
    row = MT.growth(m, bad)
    assert any(c["status"] == "FAIL" for c in row["checks"]) and row["label"] == A.NODEC


def test_wrong_r0_is_caught_by_the_threshold_check(sir_dem):
    m, r, _ = sir_dem
    bad = dict(r); bad["R0num"] = r["R0num"] * 1.3
    row = MT.herd_immunity(m, bad)
    assert any(c["status"] == "FAIL" for c in row["checks"]) and row["label"] == A.NODEC


def test_integrator_disagreement_is_caught(monkeypatch, sir_dem):
    m, r, _ = sir_dem
    real, calls = MT._peak_from, []
    def faulty(s, idx, t_end):
        tp, vp, tot = real(s, idx, t_end); calls.append(1)
        return (tp, vp * 1.01, tot) if len(calls) == 2 else (tp, vp, tot)
    monkeypatch.setattr(MT, "_peak_from", faulty)
    rows = {x["key"]: x for x in MT.outbreak(m, r)}
    assert rows["peak"]["label"] == A.NODEC and rows["peak"]["checks"][0]["status"] == "FAIL"


# ---------------------------------------------------------------- reporting
def test_metrics_reach_summary_verification_and_reports(sir_closed):
    m, r, k = sir_closed
    from epimodelstudio.summary import summary
    names = [row[0] for row in summary(m, r)]
    for key in ("Early growth", "Epidemic peak", "Herd-immunity threshold"):
        assert key in names
    vnames = " ".join(x["name"] for x in r["verif"]["rows"])
    assert "Peak agrees across two integrators" in vnames and "Early growth measured in a simulation" in vnames
    from epimodelstudio import repro
    r = {**r, "record": repro.run_record(m, r)}
    md = report.build_markdown(m, r, {}, ".")
    assert "Outcome measures" in md and "Final epidemic size" in md


# ------------------------------------------------------------------ host-vector models: each population is measured on its own
def _vec(name="dengue_esteva_vargas", **kw):
    return _run(name, **kw)


def test_populations_split_hosts_from_vectors_and_leave_single_population_models_alone():
    m = templates.TEMPLATES["dengue_esteva_vargas"]()
    assert MT.populations(m) == [["Sh", "Ih", "Rh"], ["Sv", "Iv"]]
    for name in ("sir_demography", "seir_demography", "sir_closed", "cholera_two_pathways", "anthrax"):
        assert len(MT.populations(templates.TEMPLATES[name]())) == 1, name
    assert [len(MT.populations(templates.TEMPLATES[n]())) for n in ("ross_macdonald", "malaria_chitnis")] == [2, 2]


def test_host_vector_peak_and_total_infections_are_per_population():
    m, r, by = _vec()
    s = A.simulate(m, t_end=m.t_end, n=4000)
    t, Y = s[0], s[1]
    names = [str(c) for c in A.lam_rhs(m)[0]]
    ih, iv = Y[names.index("Ih")], Y[names.index("Iv")]
    assert by["peak"]["value"] == pytest.approx(ih.max(), rel=1e-3)           # humans only
    assert by["peak_2"]["value"] == pytest.approx(iv.max(), rel=1e-3)         # mosquitoes only
    assert by["peak"]["value"] + by["peak_2"]["value"] > 1.2 * max(by["peak"]["value"], by["peak_2"]["value"])   # the old sum is not what is reported
    assert by["peak"]["prevalence"] == pytest.approx(by["peak"]["value"] / m.parameters["N_h"], rel=0.3)    # a share of the humans, not of humans plus mosquitoes
    assert "among Sh, Ih, Rh" in by["peak"]["text"] and "among Sv, Iv" in by["peak_2"]["text"]


def test_host_vector_total_infections_equal_each_populations_own_cumulative_flow():
    from scipy.integrate import solve_ivp
    m, r, by = _vec()
    P = m.parameters
    names, f = A.lam_rhs(m); nm = [str(c) for c in names]
    def aug(t, y):
        Sh, Sv, Ih, Iv = y[nm.index("Sh")], y[nm.index("Sv")], y[nm.index("Ih")], y[nm.index("Iv")]
        return np.concatenate([f(t, y[:5]), [P["b"] * P["beta_hv"] * Sh * Iv / P["N_h"], P["b"] * P["beta_vh"] * Sv * Ih / P["N_h"]]])
    y0 = [m.init[str(c)] for c in names] + [0.0, 0.0]
    s = solve_ivp(aug, (0, m.t_end), y0, method="Radau", rtol=1e-10, atol=1e-12)
    assert by["attack"]["value"] == pytest.approx(s.y[5, -1], rel=1e-5)       # new human infections (Sh -> Ih)
    assert by["attack_2"]["value"] == pytest.approx(s.y[6, -1], rel=1e-5)     # new mosquito infections (Sv -> Iv)
    assert by["attack"]["per_capita"] == pytest.approx(s.y[5, -1] / m.parameters["N_h"], rel=1e-5)


def test_host_vector_plain_language_never_adds_hosts_and_vectors_and_states_the_two_step_reproduction_number():
    m, r, by = _vec()
    from epimodelstudio import plain as PL
    pl = PL.plain(m, r); keys = [p["key"] for p in pl["points"]]
    assert {"peak", "attack", "peak_2", "attack_2"} <= set(keys)
    spread = next(p for p in pl["points"] if p["key"] == "spread")["text"]
    assert "full round of transmission" in spread and f"{r['R0num'] ** 2:.3g}" in spread
    ms, rs, _ = _run("sir_demography"); single = PL.plain(ms, rs)["points"]
    assert "peak_2" not in [p["key"] for p in single]
    assert "passes the infection on" in next(p for p in single if p["key"] == "spread")["text"]


def test_single_population_results_are_unchanged_by_the_grouping(sir_dem):
    m, r, by = sir_dem
    assert "peak_2" not in by and "group" in by["peak"] and by["peak"]["group"] is None
