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
