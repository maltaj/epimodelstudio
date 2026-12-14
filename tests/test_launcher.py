"""T34: the start script (start.py), the hosted-pilot Dockerfile and the proxy-aware client address."""
import importlib.util
import os
import socket
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("start_script", os.path.join(ROOT, "start.py"))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


def test_python_version_check():
    assert S.python_ok((3, 11)) and S.python_ok((3, 13)) and not S.python_ok((3, 10)) and not S.python_ok((2, 7))
    assert S.python_ok()                                  # the Python running the tests is new enough


def test_venv_python_path_follows_the_platform():
    p = S.venv_python("/x").replace("\\", "/")
    assert p.endswith("/.venv/Scripts/python.exe" if os.name == "nt" else "/.venv/bin/python")


def test_requirements_hash_changes_with_either_file(tmp_path):
    for n in S.REQUIREMENTS:
        (tmp_path / n).write_text("numpy\n")
    a = S.requirements_hash(str(tmp_path))
    (tmp_path / "requirements-api.txt").write_text("numpy\nfastapi\n")
    assert S.requirements_hash(str(tmp_path)) != a


def test_pick_port_skips_a_busy_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        busy = s.getsockname()[1]
        s.listen(1)
        got = S.pick_port(busy)
    assert got is not None and got != busy
    assert S.pick_port(busy) == busy                      # free again once the socket is closed


def test_the_real_requirements_files_are_listed_and_exist():
    for n in S.REQUIREMENTS:
        assert os.path.exists(os.path.join(ROOT, n))


def test_windows_start_file_uses_windows_line_endings_and_calls_start_py():
    raw = open(os.path.join(ROOT, "start.bat"), "rb").read()
    assert b"\r\n" in raw and b"start.py" in raw and b"pause" in raw


def test_dockerfile_builds_the_web_page_and_listens_on_the_port_given_by_the_host():
    d = open(os.path.join(ROOT, "Dockerfile")).read()
    assert "npm run build" in d and "${PORT:-8080}" in d and "0.0.0.0" in d and "EPIMODELSTUDIO_TRUST_PROXY=1" in d
    assert "USER app" in d                                # the server does not run as root


def test_client_address_uses_the_last_forwarded_entry_only_when_the_proxy_is_trusted():
    from epimodelstudio_api.app import client_ip
    from epimodelstudio_api.config import Config

    class Req:
        def __init__(self, xff, host="10.0.0.1"):
            self.headers = {"x-forwarded-for": xff} if xff is not None else {}
            self.client = type("C", (), {"host": host})()

    cfg = Config(); cfg.trust_proxy = False
    assert client_ip(Req("1.2.3.4, 5.6.7.8"), cfg) == "10.0.0.1"
    cfg.trust_proxy = True
    assert client_ip(Req("1.2.3.4, 5.6.7.8"), cfg) == "5.6.7.8"       # a visitor-written first entry is ignored
    assert client_ip(Req(None), cfg) == "10.0.0.1"
    assert client_ip(Req(""), cfg) == "10.0.0.1"


def test_one_dash_port_and_host_are_accepted_as_well():
    import subprocess
    for mod, args in (("epimodelstudio_api", ["-port", "8000", "-host", "127.0.0.1", "--help"]),):
        r = subprocess.run([sys.executable, "-m", mod] + args, cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0 and "--port" in r.stdout
    r = subprocess.run([sys.executable, os.path.join(ROOT, "start.py"), "-port", "8123", "--help"], capture_output=True, text=True)
    assert r.returncode == 0


# ------------------------------------------------------------------ classroom use: raised analysis cap and the self-check
def test_local_launcher_raises_the_hourly_analysis_cap_but_keeps_a_value_the_user_set():
    assert int(S.child_env(environ={})["EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR"]) >= 200
    assert int(S.child_env(share=True, environ={})["EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR"]) >= 200
    assert S.child_env(environ={"EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR": "5"})["EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR"] == "5"


def test_forty_different_analyses_in_one_hour_are_accepted_with_the_launcher_setting(tmp_path, monkeypatch):
    """A student changing a parameter 40 times in one session must not be stopped (the public default of 30 per hour would stop them)."""
    import copy
    import time
    from fastapi.testclient import TestClient
    import epimodelstudio as E
    from epimodelstudio import repro
    from epimodelstudio_api import Config, create_app
    monkeypatch.setenv("EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR", S.child_env(environ={})["EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR"])
    app = create_app(Config(data_dir=str(tmp_path / "data"), web_dir=None, job_timeout_s=120))
    c = TestClient(app, raise_server_exceptions=False)
    try:
        base = repro.model_to_doc(E.TEMPLATES["sir_closed"]())
        for i in range(40):
            d = copy.deepcopy(base)
            d["model"]["parameters"]["beta"]["value"] = round(0.30 + 0.01 * i, 2)     # a different model each time, so the cache cannot answer it
            r = c.post("/api/analyses", json=d)
            assert r.status_code == 202, (i, r.status_code, r.text)
            jid = r.json()["id"]
            end = time.time() + 120
            while time.time() < end and c.get(f"/api/analyses/{jid}").json()["status"] not in ("done", "failed", "timeout"):
                time.sleep(0.2)
    finally:
        app.state.store.shutdown()


def test_default_cap_without_the_launcher_is_still_30(monkeypatch):
    from epimodelstudio_api import Config
    monkeypatch.delenv("EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR", raising=False)
    assert Config().per_ip_per_hour == 30


def test_check_helpers_report_plain_results(tmp_path):
    ok, text = S.check_python((3, 11)); assert ok and "3.11" in text
    ok, text = S.check_python((3, 9)); assert not ok and "too old" in text
    ok, text = S.check_disk(str(tmp_path), minimum_gb=0.0001); assert ok and "GB free" in text
    ok, text = S.check_disk(str(tmp_path), minimum_gb=10 ** 9); assert not ok and "needed" in text
    ok, notes = S.check_folder("C:/Users/a/OneDrive/Documents/epimodelstudio"); assert not ok and "synchronised" in notes[0]
    ok, notes = S.check_folder("C:/epimodelstudio"); assert ok
    ok, notes = S.check_folder("C:/Users/a/Downloads/epimodelstudio_v0_11_3.zip/epimodelstudio"); assert not ok


def test_check_reports_a_missing_web_page_and_writes_the_result_file(tmp_path):
    shutil_root = tmp_path / "copy"
    shutil_root.mkdir()
    for n in S.REQUIREMENTS:
        (shutil_root / n).write_text("numpy\n")
    lines = []
    ok = S.run_checks(root=str(shutil_root), say=lines.append, install=False)
    text = "\n".join(map(str, lines))
    assert not ok and "PROBLEM" in text and "web/dist" in text and "problem(s) found" in text
    assert (shutil_root / "self_check.txt").exists()
    assert "System:" in (shutil_root / "self_check.txt").read_text()
