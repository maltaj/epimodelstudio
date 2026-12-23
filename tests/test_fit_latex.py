"""LaTeX and PDF export with a fit record (fitting, step 8c)."""
import copy
import os
import shutil
import zipfile

import pytest

from epimodelstudio import fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_record as FR, fit_region as RG, fit_ident as ID, fit_report as FRP, report as R
from epimodelstudio.latex import tag
import test_fit_profile as T


@pytest.fixture(scope="module")
def rec():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, initial={"I": dict(min=1, max=1000, start=10)}, n_starts=3, seed=1))
    return FR.build(fit, PR.profile(fit), RG.sample_region(fit, n_sets=10), ID.identify_fit(fit, n_points=3))


@pytest.fixture(scope="module")
def out(rec, tmp_path_factory):
    d = str(tmp_path_factory.mktemp("tex"))
    R.run(T.sir_model(), d, fit=rec)
    return d


def test_the_tex_holds_the_section_the_note_and_the_overview_statement(out, rec):
    tex = open(os.path.join(out, "report.tex"), encoding="utf-8").read()
    assert r"\section{Fitting to data}" in tex and r"\textsc{[estimated]}" in tex
    assert "hold at the fitted values only" in tex                                  # the note under the title
    assert tex.count("beta is ESTIMATED at") >= 2                                   # the Overview statement and the estimates list
    assert "What these numbers do not say" in rec_text(tex) and rec["fit_record_sha256"][:32] in tex
    assert r"\includegraphics[width=.8\linewidth]{fit.png}" in tex
    for bad in ("**", "`", "✔", "✘", "–"):
        assert bad not in tex.split(r"\section{Fitting to data}")[1].split(r"\appendix")[0], bad


def rec_text(tex):
    return tex.split(r"\section{Fitting to data}")[1]


def test_an_open_interval_and_a_not_decided_fit_are_worded_in_the_tex(rec):
    r = copy.deepcopy(rec)
    r["intervals"]["init:I"].update(lower_open=True, lower=1.0)
    row = next(x for x in FRP.section_tex(r, tag).replace(r"\\ ", "\n").splitlines() if "init:I &" in x)
    assert "(open)" in row and "not determined by these data" in row
    r["label"] = "NOT DECIDED"; r["label_reasons"] = ["check failed: The gradient"]
    text = FRP.section_tex(r, tag)
    assert r"\textsc{[not decided]}" in text and "The fit is not decided" in text and "Treat the numbers below as unchecked" in text


def test_special_characters_are_escaped(rec):
    assert FRP.tex_text("a_b & 50 % of x <= y") == r"a\_b \& 50 \% of x $<$= y"
    assert FRP.tex_text("≤ ✔ ✘ **bold** `code`") == "$\\le$ pass FAILED bold code"


def test_the_latex_bundle_carries_the_fit_files(out):
    with zipfile.ZipFile(os.path.join(out, "latex_bundle.zip")) as z:
        names = z.namelist()
    assert "fit_record.json" in names and "model_before_fit.json" in names and "fit.png" in names


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="LaTeX not installed")
def test_the_pdf_builds_with_the_section(out):
    assert os.path.getsize(os.path.join(out, "report.pdf")) > 10000
    log = open(os.path.join(out, "report.log"), encoding="utf-8", errors="replace").read()
    assert "Missing character" not in log and "Undefined control sequence" not in log


def test_without_a_fit_the_tex_is_unchanged(tmp_path):
    d = str(tmp_path / "plain"); R.run(T.sir_model(), d)
    tex = open(os.path.join(d, "report.tex"), encoding="utf-8").read()
    assert "Fitting to data" not in tex and "fitted values" not in tex
