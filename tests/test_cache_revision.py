"""Saved results are reused for the same model, but not after the printed output has changed (report revision)."""
import time

from fastapi.testclient import TestClient

import epimodelstudio as E
from epimodelstudio import repro
from epimodelstudio_api import Config, create_app


def _finish(c, jid):
    t = time.time()
    while time.time() - t < 300:
        if c.get(f"/api/analyses/{jid}").json()["status"] in ("done", "failed", "timeout"):
            return
        time.sleep(1)
    raise AssertionError("did not finish")


def test_new_report_revision_does_not_reuse_old_results(tmp_path, monkeypatch):
    app = create_app(Config(data_dir=str(tmp_path / "data"), web_dir=None))
    c = TestClient(app, raise_server_exceptions=False)
    try:
        doc = repro.model_to_doc(E.TEMPLATES["sir_closed"]())
        a = c.post("/api/analyses", json=doc).json()["id"]
        _finish(c, a)
        assert c.post("/api/analyses", json=doc).json()["id"] == a            # same model, same revision: reused
        monkeypatch.setattr(E.settings, "REPORT_REVISION", E.settings.REPORT_REVISION + 1)
        b = c.post("/api/analyses", json=doc).json()["id"]
        assert b != a                                                          # new revision: analysed again
    finally:
        app.state.store.shutdown()
