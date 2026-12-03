"""Windows can refuse to replace job.json while another request is reading it; the job must still run and finish."""
import os
import time

import pytest
from fastapi.testclient import TestClient

import epimodelstudio as E
from epimodelstudio import repro
from epimodelstudio_api import Config, create_app


def test_job_survives_refused_file_replace(tmp_path, monkeypatch):
    real = os.replace
    state = {"fail": 0}

    def flaky(src, dst, *a, **k):
        if str(dst).endswith("job.json") and state["fail"] < 3:
            state["fail"] += 1
            raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        return real(src, dst, *a, **k)

    cfg = Config(data_dir=str(tmp_path / "data"), web_dir=None)
    app = create_app(cfg)
    c = TestClient(app, raise_server_exceptions=False)
    try:
        monkeypatch.setattr(os, "replace", flaky)
        doc = repro.model_to_doc(E.TEMPLATES["sir_closed"]())
        r = c.post("/api/analyses", json=dict(model=doc) if "model" not in doc else doc)
        assert r.status_code in (200, 201, 202), r.text
        jid = r.json()["id"]
        t = time.time()
        while time.time() - t < 300:
            st = c.get(f"/api/analyses/{jid}").json()["status"]
            if st in ("done", "failed", "timeout"):
                break
            time.sleep(1)
        assert state["fail"] == 3                 # the refusals really happened
        assert st == "done"
    finally:
        app.state.store.shutdown()
