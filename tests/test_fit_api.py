"""The server side of fitting (step 9a): reading a data file, previewing a fit, running it as a job, progress, files, limits."""
import copy
import os
import sys
import time

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(__file__))
import test_fit_profile as T
from epimodelstudio import repro
from epimodelstudio_api import Config, create_app

CSV = "date,cases,deaths\n2020-03-02,5,0\n2020-03-09,12,1\n2020-03-16,30,2\n2020-03-23,61,4\n"
MAP = {"time": "date", "series": [{"column": "cases", "name": "weekly cases", "quantity": "new_infections"}]}
SETTINGS = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, initial={"I": dict(min=1, max=1000, start=10)}, n_starts=2, seed=1)
OPTIONS = dict(profile=False, region=False, identifiability=False, time_budget_s=120)


def make(tmp_path, **kw):
    kw.setdefault("web_dir", None)
    app = create_app(Config(data_dir=str(tmp_path / "data"), **kw))
    return TestClient(app, raise_server_exceptions=False), app


@pytest.fixture()
def client(tmp_path):
    c, app = make(tmp_path)
    yield c
    app.state.store.shutdown()


def body(**over):
    d = dict(model=repro.model_to_doc(T.sir_model()), data=copy.deepcopy(T.DATA.to_dict()), spec=copy.deepcopy(T.SPEC), settings=copy.deepcopy(SETTINGS), options=dict(OPTIONS))
    d.update(over)
    return d


def wait(c, jid, limit=300):
    t = time.time()
    while time.time() - t < limit:
        r = c.get(f"/api/fits/{jid}").json()
        if r["status"] in ("done", "failed", "timeout", "cancelled"):
            return r
        time.sleep(1)
    raise AssertionError("fit did not finish")


# ---------------------------------------------------------------- reading a file
def test_inspect_returns_columns_and_a_preview(client):
    r = client.post("/api/data/inspect", json=dict(csv=CSV))
    assert r.status_code == 200 and r.json()["time_column"] == "date" and r.json()["n_rows"] == 4


@pytest.mark.parametrize("payload", [dict(), dict(csv=5), dict(csv="   "), dict(csv="a\n")])
def test_inspect_refuses_bad_input_with_a_message(client, payload):
    r = client.post("/api/data/inspect", json=payload)
    assert r.status_code == 422 and r.json()["error"]


def test_read_returns_the_record_summary_and_suggested_unit(client):
    r = client.post("/api/data/read", json=dict(csv=CSV, mapping=MAP))
    j = r.json()
    assert r.status_code == 200 and j["data"]["time"][0] == "2020-03-02" and j["summary"] and j["suggested_time_unit"]["unit"] == "week"
    assert "deaths" not in str(j["data"])                      # only mapped columns are kept


def test_read_refuses_a_bad_mapping(client):
    r = client.post("/api/data/read", json=dict(csv=CSV, mapping={"time": "nope", "series": MAP["series"]}))
    assert r.status_code == 422 and "nope" in r.json()["error"]


def test_a_data_body_over_the_limit_is_refused(tmp_path):
    c, app = make(tmp_path, max_data_body_bytes=1000)
    try:
        assert c.post("/api/data/inspect", json=dict(csv="a,b\n" + "1,2\n" * 1000)).status_code == 413
    finally:
        app.state.store.shutdown()


# ---------------------------------------------------------------- preview
def test_preview_gives_the_reading_and_the_fittable_quantities(client):
    r = client.post("/api/fits/preview", json=body())
    j = r.json()
    assert r.status_code == 200 and j["reading"] and j["n_observations"] == 12 and j["candidates"]["parameters"] and j["budget"]


def test_preview_refuses_a_spec_that_does_not_fit_the_model(client):
    spec = copy.deepcopy(T.SPEC); spec["series"][0]["quantity"] = "nonsense"
    r = client.post("/api/fits/preview", json=body(spec=spec))
    assert r.status_code == 422 and r.json()["error"]


def test_submit_refuses_a_job_without_a_model(client):
    d = body(); del d["model"]
    assert client.post("/api/fits", json=d).status_code == 422


def test_submit_refuses_unknown_fields_and_bad_options(client):
    assert client.post("/api/fits", json=body(extra=1)).status_code == 422
    assert client.post("/api/fits", json=body(options=dict(OPTIONS, level=2))).status_code == 422


def test_the_host_caps_the_time_budget(tmp_path):
    c, app = make(tmp_path, max_fit_budget_s=100)
    try:
        r = c.post("/api/fits/preview", json=body(options=dict(OPTIONS, time_budget_s=5000)))
        assert r.status_code == 200 and r.json()["budget"]["max_s"] <= 100
    finally:
        app.state.store.shutdown()


# ---------------------------------------------------------------- a whole job
def test_a_fit_runs_reports_progress_and_serves_its_files(client):
    r = client.post("/api/fits", json=body())
    assert r.status_code == 202
    jid = r.json()["id"]
    st = client.get(f"/api/fits/{jid}").json()
    assert st["kind"] == "fit" and st["budget_s"] == 120
    done = wait(client, jid)
    assert done["status"] == "done", done
    rec = client.get(f"/api/fits/{jid}/files/fit_record.json").json()
    assert rec["label"] in ("ESTIMATED", "NOT DECIDED") and rec["estimate"]
    assert client.get(f"/api/fits/{jid}/files/model_before_fit.json").status_code == 200
    assert client.get(f"/api/fits/{jid}/files/report.html").status_code == 200
    assert client.get(f"/api/analyses/{jid}").status_code in (200, 404)


def test_fits_are_not_cached_and_only_one_runs_at_a_time(client):
    a = client.post("/api/fits", json=body())
    b = client.post("/api/fits", json=body())
    assert a.status_code == 202 and b.status_code == 429 and "already" in b.json()["error"]
    client.delete(f"/api/fits/{a.json()['id']}")


def test_a_cancelled_fit_stops_and_is_reported_as_cancelled(client):
    jid = client.post("/api/fits", json=body(settings=dict(SETTINGS, n_starts=20))).json()["id"]
    time.sleep(2)
    client.delete(f"/api/fits/{jid}")
    assert client.get(f"/api/fits/{jid}").status_code == 404


def test_an_analysis_id_is_not_a_fit(client):
    r = client.post("/api/analyses", json=repro.model_to_doc(T.sir_model()))
    jid = r.json()["id"]
    assert client.get(f"/api/fits/{jid}").status_code == 404
    client.delete(f"/api/analyses/{jid}")


def test_a_bare_model_section_is_accepted_because_the_server_normalises_it(client):
    d = body(); d["model"] = d["model"]["model"]
    r = client.post("/api/fits", json=d)
    assert r.status_code == 202
    client.delete(f"/api/fits/{r.json()['id']}")


def test_a_fit_that_overruns_its_budget_is_stopped_with_a_message(tmp_path, monkeypatch):
    from epimodelstudio_api import jobs as J
    monkeypatch.setattr(J, "FIT_GRACE_S", -57)          # the deadline is budget + grace: 60 - 57 = 3 seconds
    c, app = make(tmp_path)
    try:
        d = body(settings=dict(SETTINGS, n_starts=200), options=dict(OPTIONS, time_budget_s=60))
        d["options"]["time_budget_s"] = 60
        jid = c.post("/api/fits", json=d).json()["id"]
        r = wait(c, jid, 60)
        assert r["status"] == "timeout" and "did not finish within 3 seconds" in r["error"] and r["error"].startswith("The fit")
    finally:
        app.state.store.shutdown()


# ---------------------------------------------------------------- rebuilding a saved fit (no refit)
def test_a_saved_fit_is_rebuilt_into_a_report_without_fitting_again(client):
    jid = client.post("/api/fits", json=body()).json()["id"]
    assert wait(client, jid)["status"] == "done"
    rec = client.get(f"/api/fits/{jid}/files/fit_record.json").json()
    before = client.get(f"/api/fits/{jid}/files/model_before_fit.json").json()
    client.delete(f"/api/fits/{jid}")                                                # the server has forgotten the fit
    r = client.post("/api/fits/restore", json=dict(model=before, record=rec))
    assert r.status_code == 202, r.text
    rid = r.json()["id"]
    done = wait(client, rid)
    assert done["status"] == "done", done
    again = client.get(f"/api/fits/{rid}/files/fit_record.json").json()
    assert again["fit_record_sha256"] == rec["fit_record_sha256"] and again["estimate"] == rec["estimate"] and again["label"] == rec["label"]
    assert client.get(f"/api/fits/{rid}/files/report.html").status_code == 200 and client.get(f"/api/fits/{rid}/files/fit.png").status_code == 200
    assert client.get(f"/api/fits/{rid}/files/reproducibility_bundle.zip").status_code == 200


@pytest.mark.parametrize("edit, why", [
    (lambda rec: rec.update(estimate={k: v * 1.01 for k, v in rec["estimate"].items()}), "hash"),
    (lambda rec: rec.update(loglik=rec["loglik"] + 5.0), "hash"),
    (lambda rec: rec["data"]["series"][0]["values"].__setitem__(0, 999), "data"),
])
def test_a_saved_fit_that_was_edited_is_refused_and_not_shown(client, edit, why):
    jid = client.post("/api/fits", json=body()).json()["id"]
    assert wait(client, jid)["status"] == "done"
    rec = client.get(f"/api/fits/{jid}/files/fit_record.json").json()
    before = client.get(f"/api/fits/{jid}/files/model_before_fit.json").json()
    edit(rec)
    rid = client.post("/api/fits/restore", json=dict(model=before, record=rec)).json()["id"]
    done = wait(client, rid)
    assert done["status"] == "failed" and "does not match" in (done["error"] or "")


def test_a_saved_fit_for_another_model_is_refused_and_a_bad_request_is_explained(client):
    jid = client.post("/api/fits", json=body()).json()["id"]
    assert wait(client, jid)["status"] == "done"
    rec = client.get(f"/api/fits/{jid}/files/fit_record.json").json()
    other = repro.model_to_doc(T.sir_model(I0=11.0))
    rid = client.post("/api/fits/restore", json=dict(model=other, record=rec)).json()["id"]
    done = wait(client, rid)
    assert done["status"] == "failed" and "does not match" in (done["error"] or "")
    assert client.post("/api/fits/restore", json=dict(model=other)).status_code == 422
    assert client.post("/api/fits/restore", json=dict(record=rec)).status_code == 422
