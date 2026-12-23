"""Fit record (fitting, step 8a): contents, label rule, hashes, plain-words sentences, and re-checking from the record alone."""
import copy
import json
from types import SimpleNamespace

import numpy as np
import pytest

from epimodelstudio import fit_data as FD, fit_ident as ID, fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_record as FR, fit_region as RG
import test_fit_profile as T

SETTINGS = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=3, seed=1)


@pytest.fixture(scope="module")
def parts():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, SETTINGS)
    return dict(fit=fit, profile=PR.profile(fit), region=RG.sample_region(fit, n_sets=15), ident=ID.identify_fit(fit, n_points=3))


@pytest.fixture(scope="module")
def rec(parts):
    return FR.build(parts["fit"], parts["profile"], parts["region"], parts["ident"])


def test_the_record_holds_the_data_the_hashes_the_estimate_and_every_stage(rec, parts):
    assert rec["schema"] == FR.SCHEMA and rec["label"] == "ESTIMATED" and rec["label_reasons"] == []
    assert rec["hashes"]["model"] == T.sir_model().hash and rec["hashes"]["data"] == T.DATA.data_sha256 and rec["hashes"]["spec"] == parts["fit"].likelihood.spec_sha256
    assert rec["n_observations"] == 12 and rec["estimate"]["beta"] == pytest.approx(0.4, abs=0.02) and rec["data"]["time"]
    assert rec["profile"]["intervals"] and rec["region"]["n_sets"] == 15 and rec["identifiability"]["label"] == "CHECKED NUMERICALLY"
    assert {c["source"] for c in rec["checks"]} == {"fit", "profile", "region", "identifiability", "record"} and all(c["status"] == "pass" for c in rec["checks"])
    assert any("not a prediction interval" in s for s in rec["limitations"]) and any("12 observation" in s for s in rec["limitations"])
    assert len(rec["fit_record_sha256"]) == 64 and rec["reading"]


def test_the_record_is_plain_data_and_survives_a_round_trip(rec):
    again = json.loads(json.dumps(rec))
    assert again == rec and FR.record_sha256(again) == rec["fit_record_sha256"]


def test_a_sentence_states_the_estimate_its_interval_and_how_it_was_found(rec):
    s = rec["sentences"][0]
    iv = rec["intervals"]["beta"]
    assert s.startswith("beta is ESTIMATED at 0.40") and f"{iv['lower']:.4g} to {iv['upper']:.4g}" in s and "approximate" in s and "12 observations" in s


def test_an_open_interval_is_said_to_be_undetermined_not_given_as_a_range(parts):
    pr = SimpleNamespace(**{**parts["profile"].__dict__}, to_dict=parts["profile"].to_dict)
    pr.intervals = [dict(parts["profile"].intervals[0], lower_open=True, lower_status="open", lower=0.05)]
    r = FR.build(parts["fit"], pr)
    assert "do not determine it" in r["sentences"][0] and "open on the lower side" in r["sentences"][0]


def test_without_a_profile_the_record_still_builds_and_says_no_interval_was_computed(parts):
    r = FR.build(parts["fit"])
    assert r["label"] == "ESTIMATED" and "no interval was computed" in r["sentences"][0] and r["profile"] is None and r["region"] is None


def test_a_failed_check_in_any_stage_changes_the_label_to_not_decided_with_the_reason(parts):
    fit = copy.copy(parts["fit"])
    fit.checks = [dict(c) for c in fit.checks]
    fit.checks[2]["status"] = "FAIL"
    r = FR.build(fit, parts["profile"])
    assert r["label"] == "NOT DECIDED" and "gradient" in r["label_reasons"][0]
    ident = copy.copy(parts["ident"])
    ident.checks = [dict(c, status="FAIL") if i == 1 else c for i, c in enumerate(ident.checks)]
    assert FR.build(parts["fit"], ident=ident)["label"] == "NOT DECIDED"


def test_a_fit_stopped_before_it_finished_is_not_labelled_estimated(parts):
    fit = copy.copy(parts["fit"]); fit.status = "stopped: cancelled"
    r = FR.build(fit)
    assert r["label"] == "NOT DECIDED" and "stopped before finishing" in r["label_reasons"][0]


def test_a_stopped_profile_region_or_identifiability_test_keeps_the_estimate_but_says_the_extras_are_incomplete(parts):
    for key, text in (("profile", "interval calculation was stopped"), ("region", "sampling of the likelihood region was stopped"), ("ident", "identifiability test was stopped")):
        part = copy.copy(parts[key]); part.status = "stopped: time budget"
        r = FR.build(parts["fit"], **{key: part})
        assert r["label"] == "ESTIMATED" and any(text in x for x in r["limitations"]), key
    assert not any("was stopped" in x for x in FR.build(parts["fit"], parts["profile"])["limitations"])


def test_the_record_hash_changes_with_the_estimate_the_data_and_the_settings(rec):
    for path, value in ((("estimate", "beta"), 0.41), (("loglik",), -1.0), (("hashes", "data"), "0" * 64), (("hashes", "settings"), "1" * 64), (("n_observations",), 11)):
        r = copy.deepcopy(rec)
        d = r
        for p in path[:-1]:
            d = d[p]
        d[path[-1]] = value
        assert FR.record_sha256(r) != rec["fit_record_sha256"], path
    r = copy.deepcopy(rec); r["sentences"] = ["changed"]
    assert FR.record_sha256(r) == rec["fit_record_sha256"]                         # wording is not part of what was fitted


def test_verify_reproduces_the_stored_values_from_the_record_and_the_model(rec):
    v = FR.verify(json.loads(json.dumps(rec)), T.sir_model())
    assert v["status"] == "REPRODUCED" and all(r["status"] == "pass" for r in v["rows"]) and {r["key"] for r in v["rows"]} >= {"loglik", "data", "spec_hash"}


@pytest.mark.parametrize("change", ["estimate", "loglik", "data", "schema"])
def test_verify_reports_a_changed_record(rec, change):
    r = copy.deepcopy(rec)
    if change == "estimate": r["estimate"]["beta"] *= 1.01
    elif change == "loglik": r["loglik"] += 0.5
    elif change == "data": r["data"]["series"][0]["values"][0] += 1
    else: r["schema"] = "other"
    v = FR.verify(r, T.sir_model())
    assert v["status"] == "DIFFERS" and any(x["status"] == "FAIL" for x in v["rows"])


def test_verify_catches_a_loglik_that_no_longer_matches_even_when_the_hash_is_refreshed(rec):
    r = copy.deepcopy(rec); r["estimate"]["beta"] *= 1.01
    r["fit_record_sha256"] = FR.record_sha256(r)                                    # someone edits the value and recomputes the hash
    v = FR.verify(r, T.sir_model())
    assert v["status"] == "DIFFERS" and [x["key"] for x in v["rows"] if x["status"] == "FAIL"] == ["loglik"]


def test_verify_refuses_a_different_model(rec):
    m = T.sir_model(I0=25.0)
    v = FR.verify(copy.deepcopy(rec), m)
    assert v["status"] == "DIFFERS" and any(x["key"] == "model_hash" and x["status"] == "FAIL" for x in v["rows"])


def test_a_refit_with_the_stored_settings_and_seed_reaches_the_same_optimum(rec):
    v = FR.verify(copy.deepcopy(rec), T.sir_model(), refit=True)
    assert v["status"] == "REPRODUCED" and {"settings_hash", "refit"} <= {x["key"] for x in v["rows"]}


def test_settings_from_a_fit_with_initial_values_repeat_the_same_fit_settings():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    s = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, initial={"I": dict(min=1, max=1000, start=10)}, n_starts=2, seed=4)
    fit = OPT.fit(ll, s)
    frees, opts = OPT.clean_settings(FR.settings_from(fit), ll)
    assert OPT.settings_sha256(frees, opts) == fit.settings_sha256


def test_nothing_to_record_without_an_optimum():
    with pytest.raises(OPT.FitError, match="no fitted optimum"):
        FR.build(SimpleNamespace(best=None))
