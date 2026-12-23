"""Bundle and reproduce with a fit record (fitting, step 8c)."""
import json
import os
import shutil
import zipfile

import pytest

from epimodelstudio import fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_record as FR, fit_region as RG, fit_ident as ID, report as R, repro as RP
import test_fit_profile as T


@pytest.fixture(scope="module")
def rec():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, initial={"I": dict(min=1, max=1000, start=10)}, n_starts=3, seed=1))
    return FR.build(fit, PR.profile(fit), RG.sample_region(fit, n_sets=10), ID.identify_fit(fit, n_points=3))


@pytest.fixture(scope="module")
def out(rec, tmp_path_factory):
    d = str(tmp_path_factory.mktemp("bundle"))
    R.run(T.sir_model(), d, fit=rec)
    return d


@pytest.fixture()
def copy_of(out, tmp_path):
    d = str(tmp_path / "run")
    shutil.copytree(out, d)
    return d


def test_the_bundle_holds_the_fit_record_and_the_model_before_the_fit(out):
    with zipfile.ZipFile(os.path.join(out, "reproducibility_bundle.zip")) as z:
        names = z.namelist(); readme = z.read("README.txt").decode(); sums = z.read("SHA256SUMS.txt").decode()
    for n in ("fit_record.json", "model_before_fit.json", "model.json"):
        assert n in names and n in sums and n in readme
    assert "fit record" in readme.lower() or "fit_record.json" in readme


def test_the_run_record_and_results_point_at_the_fit(out, rec):
    run = json.load(open(os.path.join(out, "run_record.json")))
    assert run["fit"]["fit_record_sha256"] == rec["fit_record_sha256"] and run["fit"]["label"] == rec["label"]
    assert run["fit"]["model_before_fit_hash_sha256"] == T.sir_model().hash
    res = json.load(open(os.path.join(out, "results.json")))
    assert res["fit"]["label"] == rec["label"] and res["fit"]["estimate"]["beta"] == pytest.approx(rec["estimate"]["beta"])


def test_the_stored_fit_record_is_the_one_that_was_built(out, rec):
    assert json.load(open(os.path.join(out, "fit_record.json")))["fit_record_sha256"] == rec["fit_record_sha256"]
    assert RP.load_model(os.path.join(out, "model_before_fit.json")).hash == T.sir_model().hash
    assert RP.load_model(os.path.join(out, "model.json")).param_info["beta"]["source"] == "fitted (ESTIMATED)"


def test_reproduce_checks_the_fit_as_well_as_the_analysis(out):
    res = RP.reproduce(out)
    assert res["status"] == "REPRODUCED" and res["fit_status"] == "REPRODUCED", res["differences"]


def test_a_changed_estimate_in_the_fit_record_is_found(copy_of):
    p = os.path.join(copy_of, "fit_record.json"); d = json.load(open(p))
    d["estimate"]["beta"] *= 1.01
    json.dump(d, open(p, "w"))
    res = RP.reproduce(copy_of)
    assert res["status"] == "DIFFERS" and res["fit_status"] == "DIFFERS" and any(x.startswith("fit:") for x in res["differences"])


def test_a_missing_model_before_the_fit_is_found(copy_of):
    os.remove(os.path.join(copy_of, "model_before_fit.json"))
    res = RP.reproduce(copy_of)
    assert res["status"] == "DIFFERS" and res["fit_status"] == "DIFFERS"


def test_a_fit_record_from_another_run_is_found(copy_of, rec):
    p = os.path.join(copy_of, "run_record.json"); d = json.load(open(p))
    d["fit"]["fit_record_sha256"] = "0" * 64
    json.dump(d, open(p, "w"))
    assert RP.reproduce(copy_of)["fit_status"] == "DIFFERS"


def test_without_a_fit_nothing_changes(tmp_path):
    d = str(tmp_path / "plain")
    R.run(T.sir_model(), d)
    with zipfile.ZipFile(os.path.join(d, "reproducibility_bundle.zip")) as z:
        names = z.namelist()
    assert "fit_record.json" not in names and "model_before_fit.json" not in names
    assert "fit" not in json.load(open(os.path.join(d, "run_record.json"))) and "fit" not in json.load(open(os.path.join(d, "results.json")))
    res = RP.reproduce(d)
    assert res["status"] == "REPRODUCED" and res["fit_status"] is None
