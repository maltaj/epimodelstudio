import json, os, subprocess, sys, zipfile
import numpy as np, pytest
import epimodelstudio as E
from epimodelstudio import repro as RP, settings as ST

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_model_file_round_trip_preserves_hash_and_content(tmp_path):
    for name in ["sir_demography", "tb_reinfection", "cholera_two_pathways", "ross_macdonald"]:
        m = E.TEMPLATES[name](); p = E.save_model(m, str(tmp_path / f"{name}.json"))
        m2 = E.load_model(p)
        assert m2.hash == m.hash and m2.to_dict() == m.to_dict()


def test_hash_changes_with_any_mathematical_change_but_not_with_layout():
    m = E.TEMPLATES["seir_demography"](); h = m.hash
    m.parameters["beta"] *= 1.0001; assert m.hash != h
    m = E.TEMPLATES["seir_demography"](); m.init["I"] += 1e-6; assert m.hash != h
    m = E.TEMPLATES["seir_demography"](); m.flows[0].rate += " "; assert m.hash != h
    m = E.TEMPLATES["seir_demography"](); E.apply_layout(m, {"E": [3.5, 2.0]}); assert m.hash == h


def test_edited_model_file_is_flagged(tmp_path):
    p = E.save_model(E.TEMPLATES["sir_demography"](), str(tmp_path / "m.json"))
    doc = json.load(open(p)); doc["model"]["parameters"]["beta"] = 9.0; json.dump(doc, open(p, "w"))
    assert any("edited after it was exported" in w for w in E.load_model(p).warnings)


def test_unknown_schema_is_refused(tmp_path):
    p = tmp_path / "m.json"; json.dump({"schema": "other/9", "model": {}}, open(p, "w"))
    with pytest.raises(E.ModelError, match="Unknown model file format"):
        E.load_model(str(p))


def test_analysis_is_deterministic_including_all_random_checks():
    m = E.TEMPLATES["seir_demography"]()
    r1, r2 = E.analyse(m), E.analyse(E.TEMPLATES["seir_demography"]())
    d1, k1 = RP.results_digest(r1); d2, k2 = RP.results_digest(r2)
    assert d1 == d2 and k1 == k2
    assert [x["detail"] for x in r1["verif"]["rows"] if x["key"] in ("dfe", "jacobian")] == \
           [x["detail"] for x in r2["verif"]["rows"] if x["key"] in ("dfe", "jacobian")]       # same random samples, same residuals


def test_digest_changes_when_the_model_changes():
    a = E.analyse(E.TEMPLATES["seir_demography"]()); b = E.analyse(E.TEMPLATES["seir_demography"](beta=1.1))
    assert RP.results_digest(a)[0] != RP.results_digest(b)[0]


def test_run_writes_record_files_appendix_and_bundle(tmp_path):
    m = E.TEMPLATES["sir_demography"](); r = E.run(m, str(tmp_path))
    rec = json.load(open(tmp_path / "run_record.json"))
    assert rec["model"]["hash_sha256"] == m.hash and rec["engine"]["version"] == ST.ENGINE_VERSION
    assert rec["settings"]["simulation"]["rtol"] == ST.SIM["rtol"] and rec["settings"]["verification"]["seed"] == ST.VERIFY["seed"]
    assert rec["environment"]["numpy"] == np.__version__
    md = (tmp_path / "report.md").read_text()
    assert "Appendix: Reproducibility" in md and m.hash in md
    assert "Reproducibility" in (tmp_path / "report.tex").read_text()
    names = zipfile.ZipFile(tmp_path / "latex_bundle.zip").namelist()
    assert "model.json" in names and "run_record.json" in names and r["pdf_ok"]


def test_reproduce_confirms_a_clean_rerun_and_detects_tampering(tmp_path):
    E.run(E.TEMPLATES["seir_demography"](), str(tmp_path))
    res = RP.reproduce(str(tmp_path))
    assert res["status"] == "REPRODUCED" and res["same_digest"] and res["differences"] == []
    # change a parameter in the stored model: the model no longer matches the record, and the numbers differ
    doc = json.load(open(tmp_path / "model.json", encoding="utf-8")); entry = doc["model"]["parameters"]["beta"]
    if isinstance(entry, dict): entry["value"] *= 1.5          # v2 files keep the value (and its unit) in an object
    else: doc["model"]["parameters"]["beta"] = entry * 1.5
    json.dump(doc, open(tmp_path / "model.json", "w", encoding="utf-8"))
    res2 = RP.reproduce(str(tmp_path))
    assert res2["status"] == "DIFFERS" and not res2["same_digest"]
    # tamper only with the recorded digest
    E.run(E.TEMPLATES["seir_demography"](), str(tmp_path))
    rec = json.load(open(tmp_path / "run_record.json")); rec["results_digest_sha256"] = "0" * 64; json.dump(rec, open(tmp_path / "run_record.json", "w"))
    assert RP.reproduce(str(tmp_path))["status"] == "DIFFERS"


def test_cli_template_run_reproduce(tmp_path):
    env = {**os.environ, "PYTHONPATH": ROOT}
    py = lambda *a: subprocess.run([sys.executable, "-m", "epimodelstudio", *a], capture_output=True, text=True, env=env, cwd=tmp_path)
    assert "sir_demography" in py("templates").stdout
    assert py("template", "sir_demography", "m.json").returncode == 0
    out = py("run", "m.json", "out"); assert out.returncode == 0, out.stderr
    assert (tmp_path / "out" / "report.pdf").exists()
    rep = py("reproduce", "out"); assert rep.returncode == 0 and "REPRODUCED" in rep.stdout
    bad = tmp_path / "bad.json"; doc = json.load(open(tmp_path / "m.json")); doc["model"]["parameters"]["gamma"] = -1; json.dump(doc, open(bad, "w"))
    r = py("run", "bad.json", "o2"); assert r.returncode == 2 and "negative" in r.stdout


def test_settings_in_record_are_the_ones_the_code_uses():
    # the engine reads these values from settings.py; changing them changes results (guards against a record that merely claims a setting)
    from epimodelstudio import analysis as A
    m = E.TEMPLATES["sir_demography"]()
    t1, y1 = A.simulate(m, t_end=50)
    old = dict(ST.SIM); ST.SIM.update(rtol=1e-3, atol=1e-3)
    try: t2, y2 = A.simulate(m, t_end=50)
    finally: ST.SIM.clear(); ST.SIM.update(old)
    assert np.max(np.abs(y1 - y2)) > 1e-8
