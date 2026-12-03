"""The HTTP API: validation of untrusted input, job lifecycle, limits, time limits, file access and report safety."""
import copy
import json
import os
import shutil
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

import epimodelstudio as E
from epimodelstudio import repro
from epimodelstudio_api import Config, create_app
from epimodelstudio_api import jobs as J

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "v1_seir_demography", "model.json")


def make(tmp_path, **kw):
    kw.setdefault("web_dir", None)          # API tests do not serve the web app (a client-normalised "/api/x/../.." would reach it)
    cfg = Config(data_dir=str(tmp_path / "data"), **kw)
    app = create_app(cfg)
    return TestClient(app, raise_server_exceptions=False), app


@pytest.fixture()
def client(tmp_path):
    c, app = make(tmp_path)
    yield c
    app.state.store.shutdown()


def doc(name="sir_closed"):
    return repro.model_to_doc(E.TEMPLATES[name]())


def wait(c, jid, limit=500):
    t = time.time()
    while time.time() - t < limit:
        r = c.get(f"/api/analyses/{jid}").json()
        if r["status"] in ("done", "failed", "timeout"):
            return r
        time.sleep(1)
    raise AssertionError("analysis did not finish")


def alive(marker):
    try:
        out = subprocess.run(["pgrep", "-f", marker], capture_output=True, text=True).stdout.split()
    except FileNotFoundError:
        pytest.skip("pgrep not available")
    return [p for p in out if p != str(os.getpid())]


# ------------------------------------------------------------------ information and validation
def test_health_and_templates(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["engine_version"]
    t = client.get("/api/templates").json()
    assert len(t) == len(E.TEMPLATES) >= 16 and {x["name"] for x in t} == set(E.TEMPLATES)
    d = client.get("/api/templates/seir_demography").json()
    assert d["schema"] == "epimodel-model/2" and d["hash"] == E.TEMPLATES["seir_demography"]().hash
    assert client.get("/api/templates/nope").status_code == 404


@pytest.mark.parametrize("name", sorted(E.TEMPLATES))
def test_every_template_validates_through_the_api(client, name):
    r = client.post("/api/models/validate", json=client.get(f"/api/templates/{name}").json())
    assert r.status_code == 200 and r.json()["summary"]["hash"] == E.TEMPLATES[name]().hash


def test_validate_returns_the_normalised_document_and_units(client):
    d = doc("seir_demography"); d["model"]["time_unit"] = "day"
    d["model"]["parameters"]["gamma"] = {"duration": 7, "duration_unit": "day", "label": "Infectious period"}
    j = client.post("/api/models/validate", json=d).json()
    g = next(p for p in j["summary"]["parameters"] if p["name"] == "gamma")
    assert g["value"] == pytest.approx(1 / 7) and g["unit"] == "1/day" and "7 days" in g["entered"]
    assert j["document"]["model"]["parameters"]["gamma"]["duration"] == 7


def test_old_format_file_and_bare_model_are_accepted(client):
    v1 = json.load(open(FIX, encoding="utf-8"))
    r = client.post("/api/models/validate", json=v1)
    assert r.status_code == 200 and any("older format" in w for w in r.json()["summary"]["warnings"])
    assert client.post("/api/models/validate", json=doc()["model"]).status_code == 200


@pytest.mark.parametrize("rate", ["__import__('os').system('echo x')", "S.__class__", "beta*S**999999", "open('f')", "beta*S^I", "lambda: 1", "beta*S*I/N; 1"])
def test_unsafe_or_unreadable_rates_are_refused_with_a_message(client, rate):
    d = doc(); d["model"]["flows"][0]["rate"] = rate
    r = client.post("/api/models/validate", json=d)
    assert r.status_code == 422 and r.json()["error"]


GARBAGE = [None, "x", 7, [], {}, {"schema": "epimodel-model/2"}, {"schema": "epimodel-model/2", "model": []},
           {"schema": "epimodel-model/2", "model": {"compartments": "abc"}}, {"schema": "epimodel-model/2", "model": {"compartments": [1, 2], "parameters": {}, "flows": []}},
           {"schema": "epimodel-model/2", "model": {"compartments": ["S"], "parameters": {"a": float("nan")}, "flows": [], "infected": [], "init": {"S": 1}, "t_end": 1}},
           {"schema": "epimodel-model/9", "model": {}}, {"schema": ["x"], "model": {}}, {"compartments": None}]


@pytest.mark.parametrize("bad", range(len(GARBAGE)))
def test_garbage_documents_never_cause_a_server_error(client, bad):
    for url in ("/api/models/validate", "/api/models/diagram", "/api/analyses"):
        r = client.post(url, content=json.dumps(GARBAGE[bad]), headers={"content-type": "application/json"})
        assert 400 <= r.status_code < 500 and r.json()["error"], (url, r.status_code, r.text[:200])


def test_mutated_valid_models_never_cause_a_server_error(client):
    import random
    rng = random.Random(3); base = doc("seir_demography")
    junk = [None, [], {}, "", -1, 1e999, "S*I", True, {"a": 1}]
    for _ in range(60):
        d = copy.deepcopy(base); node = d["model"]
        for _ in range(rng.randint(1, 3)):
            while isinstance(node, (dict, list)) and node:
                k = rng.choice(list(node)) if isinstance(node, dict) else rng.randrange(len(node))
                if rng.random() < 0.4 or not isinstance(node[k], (dict, list)):
                    node[k] = rng.choice(junk); break
                node = node[k]
            node = d["model"]
        r = client.post("/api/models/validate", content=json.dumps(d), headers={"content-type": "application/json"})
        assert r.status_code in (200, 422), (r.status_code, r.text[:200])


def test_invalid_json_and_deep_nesting_are_400(client):
    assert client.post("/api/models/validate", content=b"{not json", headers={"content-type": "application/json"}).status_code == 400
    assert client.post("/api/models/validate", content=b"\xff\xfe", headers={"content-type": "application/json"}).status_code == 400
    assert client.post("/api/models/validate", content=b"[" * 100000 + b"]" * 100000, headers={"content-type": "application/json"}).status_code in (400, 413)


def test_oversized_requests_are_refused_even_without_a_declared_length(tmp_path):
    c, app = make(tmp_path, max_body_bytes=300)
    assert c.post("/api/models/validate", json=doc()).status_code == 413
    def gen():
        for _ in range(10): yield b" " * 100
    r = c.post("/api/models/validate", content=gen(), headers={"content-type": "application/json"})
    assert r.status_code == 413
    app.state.store.shutdown()


def test_model_size_limits(tmp_path):
    c, app = make(tmp_path, max_compartments=3)
    r = c.post("/api/models/validate", json=doc("seir_demography"))
    assert r.status_code == 422 and "at most 3 compartments" in r.json()["error"]
    app.state.store.shutdown()


def test_diagram_is_a_png(client):
    r = client.post("/api/models/diagram", json=doc())
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_name_pattern_rejects_a_trailing_newline(client):
    d = doc(); d["model"]["compartments"][0] = "S\n"
    assert client.post("/api/models/validate", json=d).status_code == 422


def test_security_headers_and_cors(tmp_path, client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and "access-control-allow-origin" not in r.headers
    c, app = make(tmp_path / "b", cors_origins=["http://localhost:5173"])
    r = c.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in c.get("/api/health", headers={"Origin": "http://evil.example"}).headers
    app.state.store.shutdown()


# ------------------------------------------------------------------ ids and files
@pytest.mark.parametrize("jid", ["x", "../..", "..%2f..%2fetc", "0" * 31, "0" * 33, "G" * 32, "0" * 32])
def test_bad_or_unknown_ids_are_404(client, jid):
    assert client.get(f"/api/analyses/{jid}").status_code == 404
    assert client.get(f"/api/analyses/{jid}/files/report.html").status_code == 404
    assert client.delete(f"/api/analyses/{jid}").status_code == 404


def test_only_listed_files_can_be_downloaded(tmp_path):
    c, app = make(tmp_path); store = app.state.store
    jid = "a" * 32; os.makedirs(os.path.join(store.dir(jid), "out"))
    store._write(jid, dict(id=jid, status="done", created=time.time(), finished=time.time(), key="k", name="n", model_hash="h", error=None))
    open(os.path.join(store.dir(jid), "out", "results.json"), "w").write("{}")
    open(os.path.join(store.dir(jid), "out", "secret.txt"), "w").write("no")
    open(os.path.join(store.dir(jid), "input.json"), "w").write("{}")
    assert c.get(f"/api/analyses/{jid}/files/results.json").status_code == 200
    for name in ("secret.txt", "input.json", "job.json", "log.txt", "..%2fjob.json", "%2e%2e/job.json", "report.html"):
        assert c.get(f"/api/analyses/{jid}/files/{name}").status_code == 404, name
    app.state.store.shutdown()


# ------------------------------------------------------------------ store behaviour without running real analyses
def test_unfinished_jobs_are_marked_failed_after_a_restart(tmp_path):
    c, app = make(tmp_path); store = app.state.store
    jid = "b" * 32; os.makedirs(store.dir(jid))
    store._write(jid, dict(id=jid, status="running", created=time.time(), key="k", name="n", model_hash="h", error=None))
    store.shutdown()
    c2, app2 = make(tmp_path)
    j = c2.get(f"/api/analyses/{jid}").json()
    assert j["status"] == "failed" and "restarted" in j["error"]
    app2.state.store.shutdown()


def test_old_finished_runs_are_purged(tmp_path):
    c, app = make(tmp_path, keep_hours=1); store = app.state.store
    old, new = "c" * 32, "d" * 32
    for jid, fin in ((old, time.time() - 7200), (new, time.time())):
        os.makedirs(store.dir(jid)); store._write(jid, dict(id=jid, status="done", created=fin, finished=fin, key=jid, name="n", model_hash="h", error=None))
    store.purge()
    assert not os.path.exists(store.dir(old)) and os.path.exists(store.dir(new))
    app.state.store.shutdown()


# ------------------------------------------------------------------ limits and time limits (children are real processes)
def test_a_job_that_exceeds_the_time_limit_is_stopped_and_cleaned_up(tmp_path):
    c, app = make(tmp_path, job_timeout_s=2)
    r = c.post("/api/analyses", json=doc("seir_demography")); assert r.status_code == 202
    j = wait(c, r.json()["id"], 60)
    assert j["status"] == "timeout" and "2 seconds" in j["error"]
    time.sleep(1)
    assert alive(r.json()["id"]) == []
    app.state.store.shutdown()


def test_queue_and_rate_limits_answer_429(tmp_path):
    c, app = make(tmp_path, max_running=1, max_queued=0, job_timeout_s=30)
    r1 = c.post("/api/analyses", json=doc("seir_demography")); assert r1.status_code == 202
    r2 = c.post("/api/analyses", json=doc("sir_closed"))
    assert r2.status_code == 429 and "busy" in r2.json()["error"]
    assert c.delete(f"/api/analyses/{r1.json()['id']}").status_code == 200
    app.state.store.shutdown()
    c, app = make(tmp_path / "r", per_ip_per_hour=1, job_timeout_s=30)
    a = c.post("/api/analyses", json=doc("seir_demography")); assert a.status_code == 202
    b = c.post("/api/analyses", json=doc("sir_closed"))
    assert b.status_code == 429 and "per hour" in b.json()["error"]
    c.delete(f"/api/analyses/{a.json()['id']}")
    app.state.store.shutdown()


def test_deleting_a_running_job_stops_its_processes(tmp_path):
    c, app = make(tmp_path, job_timeout_s=120)
    jid = c.post("/api/analyses", json=doc("seir_demography")).json()["id"]
    for _ in range(40):
        if c.get(f"/api/analyses/{jid}").json()["status"] == "running": break
        time.sleep(0.25)
    assert c.delete(f"/api/analyses/{jid}").status_code == 200
    assert c.get(f"/api/analyses/{jid}").status_code == 404
    time.sleep(2)
    assert alive(jid) == []
    app.state.store.shutdown()


# ------------------------------------------------------------------ one full analysis with hostile text in every free-text field
def test_full_job_lifecycle_cache_and_hostile_text(tmp_path):
    c, app = make(tmp_path)
    d = doc(); m = d["model"]
    m["name"] = "<script>alert(1)</script> Closed SIR"
    m["time_unit"] = "day"
    m["parameters"]["beta"] = {"value": 0.5, "unit": "1/day", "label": "<img src=x onerror=alert(2)>", "source": "a|b\nc <b>bold</b>"}
    m["parameters"]["gamma"] = {"value": 0.2, "unit": "1/day", "label": "Recovery"}
    m["observations"] = [{"name": "<script>alert(3)</script>", "quantity": "new_infections", "time_unit": "day"}]
    r = c.post("/api/analyses", json=d); assert r.status_code == 202, r.text
    jid = r.json()["id"]
    j = wait(c, jid)
    assert j["status"] == "done", j
    res = j["results"]
    assert res["plain"]["headline"] and res["plain"]["points"] and res["summary"] and res["verification"]["total"] > 0
    assert res["name"].startswith("<script>")                       # results.json is data: the client must render it as text
    assert set(j["files"]) >= {"report.html", "report.md", "results.json", "diagram.png", "run_record.json"}
    # report page: nothing the user typed can run, and the page is served in a sandbox
    page = c.get(f"/api/analyses/{jid}/files/report.html")
    assert page.status_code == 200 and "sandbox" in page.headers["content-security-policy"]
    html = page.text
    for raw in ("<script>alert", "<img src=x", "<b>bold</b>"):
        assert raw not in html and raw not in c.get(f"/api/analyses/{jid}/files/report.md").text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html and "<title>&lt;script&gt;" in html
    # the same model again is answered from the finished run
    r2 = c.post("/api/analyses", json=d)
    assert r2.status_code == 200 and r2.json()["cached"] and r2.json()["id"] == jid
    # a different label is a different document: it must not reuse the old report
    d2 = copy.deepcopy(d); d2["model"]["parameters"]["gamma"]["label"] = "Recovery rate"
    r3 = c.post("/api/analyses", json=d2); assert r3.json()["id"] != jid and not r3.json()["cached"]
    c.delete(f"/api/analyses/{r3.json()['id']}")
    # reproduce the stored run with the command line tool
    out = os.path.join(app.state.store.dir(jid), "out")
    assert repro.reproduce(out)["status"] == "REPRODUCED"
    assert c.delete(f"/api/analyses/{jid}").status_code == 200 and c.get(f"/api/analyses/{jid}").status_code == 404
    app.state.store.shutdown()


def test_server_serves_the_built_web_app_with_a_strict_policy(tmp_path):
    web = tmp_path / "web"; web.mkdir(); (web / "index.html").write_text("<html>app</html>", encoding="utf-8")
    c, app = make(tmp_path, web_dir=str(web))
    try:
        r = c.get("/")
        assert r.status_code == 200 and "app" in r.text
        csp = r.headers["content-security-policy"]
        assert "default-src 'self'" in csp and "object-src 'none'" in csp and "frame-ancestors 'self'" in csp
        assert c.get("/api/health").status_code == 200            # the app mount never shadows the API
    finally:
        app.state.store.shutdown()


def test_warns_when_run_from_a_synced_folder():
    from epimodelstudio_api.__main__ import synced_folder_warning as w
    assert "OneDrive".lower() in w(r"C:\Users\x\OneDrive - Org\epimodelstudio").lower() or "onedrive" in w(r"C:\Users\x\OneDrive - Org\epimodelstudio")
    assert w("/home/x/epimodelstudio") is None


def test_advisor_endpoints(client):
    q = client.get("/api/advisor").json()
    assert len(q) >= 5 and all(x["options"] for x in q)
    r = client.post("/api/advisor/recommend", json={"answers": {"pathway": "vector", "latent": "short"}})
    assert r.status_code == 200 and r.json()["suggestions"][0]["name"] == "malaria_chitnis_2006"
    assert client.post("/api/advisor/recommend", json={"answers": {}}).json()["suggestions"] == []
    for bad in ({"answers": {"pathway": "teleport"}}, {"answers": {"x": "y"}}, {"answers": "no"}, [1]):
        assert client.post("/api/advisor/recommend", json=bad).status_code == 422, bad


def test_a_waiting_job_reports_what_it_waits_behind(tmp_path):
    c, app = make(tmp_path, max_running=1, max_queued=3, job_timeout_s=60)
    a = c.post("/api/analyses", json=doc("seir_demography")).json()["id"]
    b = c.post("/api/analyses", json=doc("sir_closed")).json()["id"]
    d = c.post("/api/analyses", json=doc("sir_demography")).json()["id"]
    for _ in range(40):
        if c.get(f"/api/analyses/{a}").json()["status"] == "running": break
        time.sleep(0.25)
    jb, jd = c.get(f"/api/analyses/{b}").json(), c.get(f"/api/analyses/{d}").json()
    assert jb["status"] == "queued" and jb["queue"] == dict(running=1, ahead=0, slots=1)
    assert jd["queue"] == dict(running=1, ahead=1, slots=1)
    assert "queue" not in c.get(f"/api/analyses/{a}").json()
    for j in (a, b, d):
        c.delete(f"/api/analyses/{j}")
    app.state.store.shutdown()


def test_a_cancelled_job_frees_its_worker_even_if_the_process_handle_was_lost(tmp_path):
    c, app = make(tmp_path, max_running=1, max_queued=3, job_timeout_s=300)
    store = app.state.store
    a = c.post("/api/analyses", json=doc("seir_demography")).json()["id"]
    for _ in range(60):
        if a in store.procs: break
        time.sleep(0.25)
    assert a in store.procs
    store.procs.pop(a)                                           # the race: delete() finds no process to kill
    b = c.post("/api/analyses", json=doc("sir_closed")).json()["id"]
    assert c.get(f"/api/analyses/{b}").json()["queue"]["running"] == 1
    c.delete(f"/api/analyses/{a}")
    for _ in range(40):                                          # the watchdog must notice and release the slot
        if not store.busy - {b}: break
        time.sleep(0.5)
    assert a not in store.busy
    assert alive(a) == []
    r = wait(c, b, 300)
    assert r["status"] == "done"
    store.shutdown()


def test_diagram_can_be_asked_for_as_svg_and_refuses_other_formats(client):
    r = client.post("/api/models/diagram?format=svg", json=doc())
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in r.content[:2000] and "sandbox" in r.headers["content-security-policy"]
    assert client.post("/api/models/diagram?format=pdf", json=doc()).status_code == 400
    assert client.post("/api/models/diagram", json=doc()).content[:4] == b"\x89PNG"      # the default is unchanged
