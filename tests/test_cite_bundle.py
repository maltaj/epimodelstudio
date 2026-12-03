"""How-to-cite text and the reproducibility bundle."""
import hashlib, io, json, os, re, zipfile
import pytest
import epimodelstudio as E
from epimodelstudio import cite, bundle, repro as RP, settings as ST


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("cite")
    m = E.TEMPLATES["seir_demography"]()
    r = E.run(m, str(d))
    return dict(dir=d, m=m, r=r, rec=r["record"])


def test_citation_names_the_tool_the_version_and_the_exact_model(run_dir):
    m, rec = run_dir["m"], run_dir["rec"]
    c = cite.citation(m, rec)
    assert ST.ENGINE_VERSION in c and m.name in c and m.hash[:16] in c and rec["created_utc"][:10] in c
    b = cite.bibtex(m, rec)
    assert b.startswith("@misc{") and m.hash in b and "author" not in b and "doi" not in b.lower()


def test_bibtex_escapes_characters_that_break_it():
    m = E.TEMPLATES["seir_demography"](); m.name = "SIR {beta} 50% & R_0 #1"
    rec = dict(engine=dict(version="9"), created_utc="2026-01-02T03:04:05+00:00", model=dict(hash_sha256="a" * 64))
    b = cite.bibtex(m, rec)
    body = b.split("note   = {", 1)[1]
    assert "\\%" in body and "\\&" in body and "\\_" in body and "\\#" in body
    assert "{beta}" not in body and "beta" in body                  # braces from the name are dropped so the entry stays balanced


def test_methods_paragraph_states_what_was_actually_used(run_dir):
    m, rec = run_dir["m"], run_dir["rec"]
    p = cite.methods_paragraph(m, rec)
    assert f"{ST.SIM['rtol']:g}" in p and f"{ST.SIM['atol']:g}" in p and ST.SIM["method"] in p
    assert str(ST.VERIFY["n_param_sets"]) in p and rec["environment"]["scipy"] in p and rec["environment"]["sympy"] in p
    assert rec["model"]["hash_sha256"][:16] in p
    assert "DERIVED" in p and "CHECKED NUMERICALLY" in p and "NOT DECIDED" in p
    assert "Diekmann" in p and "Watmough" in p
    assert not re.search(r"\b(we|our|us)\b", p, re.I)           # plain statements without an actor (T35)


def test_report_carries_the_citation_in_every_view_and_in_the_latex(run_dir):
    d = run_dir["dir"]
    html = (d / "report.html").read_text(encoding="utf-8")
    for v in ("epidemiology", "mathematics", "everything"):
        sec = re.search(rf'<section class="view" data-view="{v}">(.*?)</section>', html, re.S).group(1)
        assert "How to cite and methods text" in sec, v
    ov = re.search(r'<section class="view" data-view="overview">(.*?)</section>', html, re.S).group(1)
    assert "How to cite" not in ov                                  # the Overview stays free of appendices by design
    assert "How to cite and methods text" in (d / "report.tex").read_text(encoding="utf-8")
    assert "How to cite and methods text" in (d / "report.md").read_text(encoding="utf-8")


def test_results_json_carries_the_citation_texts(run_dir):
    res = json.load(open(run_dir["dir"] / "results.json", encoding="utf-8"))
    assert res["cite"]["citation"] == cite.citation(run_dir["m"], run_dir["rec"])
    assert res["cite"]["bibtex"].startswith("@misc{") and "`" not in res["cite"]["methods"]


def test_bundle_has_the_files_a_reviewer_needs_and_correct_checksums(run_dir):
    z = zipfile.ZipFile(run_dir["dir"] / bundle.BUNDLE_NAME)
    names = z.namelist()
    for need in ("README.txt", "SHA256SUMS.txt", "model.json", "run_record.json", "results.json", "how_to_cite.txt", "report.html", "report.md", "diagram.png"):
        assert need in names, need
    assert "report.pdf" in names                                   # LaTeX is installed in the test environment
    sums = dict((l.split("  ", 1)[1], l.split("  ", 1)[0]) for l in z.read("SHA256SUMS.txt").decode().splitlines())
    assert set(sums) == set(names) - {"README.txt", "SHA256SUMS.txt"}
    for n, h in sums.items():
        assert hashlib.sha256(z.read(n)).hexdigest() == h, n
    readme = z.read("README.txt").decode()
    assert run_dir["m"].hash in readme and run_dir["rec"]["results_digest_sha256"] in readme and "python -m epimodelstudio reproduce" in readme


def test_an_unzipped_bundle_reproduces(run_dir, tmp_path):
    zipfile.ZipFile(run_dir["dir"] / bundle.BUNDLE_NAME).extractall(tmp_path)
    res = RP.reproduce(str(tmp_path))
    assert res["status"] == "REPRODUCED" and res["differences"] == []


def test_bundle_leaves_out_the_pdf_when_there_is_none(tmp_path):
    for n in ("model.json", "run_record.json", "results.json", "report.html"):
        (tmp_path / n).write_text("{}", encoding="utf-8")
    rec = dict(model=dict(name="X", hash_sha256="h"), engine=dict(version="1"), results_digest_sha256="d", created_utc="t")
    bundle.write_bundle(str(tmp_path), rec)
    names = zipfile.ZipFile(tmp_path / bundle.BUNDLE_NAME).namelist()
    assert "report.pdf" not in names and "report.html" in names
    assert "report.pdf" not in zipfile.ZipFile(tmp_path / bundle.BUNDLE_NAME).read("README.txt").decode()
