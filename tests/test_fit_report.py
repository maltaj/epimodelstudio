"""Fitting section of the report (fitting, step 8b): the model at the fitted values, the section, the views, and no change without a fit."""
import copy
import os

import pytest

from epimodelstudio import fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_record as FR, fit_region as RG, fit_ident as ID, fit_report as FRP, report as R
import test_fit_profile as T


@pytest.fixture(scope="module")
def rec():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, initial={"I": dict(min=1, max=1000, start=10)}, n_starts=3, seed=1))
    return FR.build(fit, PR.profile(fit), RG.sample_region(fit, n_sets=10), ID.identify_fit(fit, n_points=3))


@pytest.fixture(scope="module")
def run(rec, tmp_path_factory):
    out = str(tmp_path_factory.mktemp("rep"))
    r = R.run(T.sir_model(), out, fit=rec)
    return r, out


def test_the_model_at_the_fitted_values_has_them_and_says_where_they_came_from(rec):
    m = FRP.apply_estimate(T.sir_model(), rec)
    assert m.parameters["beta"] == pytest.approx(rec["estimate"]["beta"]) and m.init["I"] == pytest.approx(rec["estimate"]["init:I"])
    assert m.param_info["beta"]["source"] == "fitted (ESTIMATED)" and m.param_info["beta"]["unit"] == "1/day"
    assert m.parameters["gamma"] == 0.2 and m.param_info["gamma"].get("source") != "fitted (ESTIMATED)"      # what was not fitted is untouched
    assert m.hash != T.sir_model().hash


def test_a_different_model_than_the_one_fitted_is_refused(rec):
    with pytest.raises(OPT.FitError, match="not the model that was fitted"):
        FRP.apply_estimate(T.sir_model(I0=25.0), rec)


def test_the_section_shows_estimates_intervals_checks_limits_and_hashes(rec):
    text = "\n".join(FRP.section_markdown(rec, lambda s: f"`[{s}]`"))
    assert "## Fitting to data `[ESTIMATED]`" in text and "| beta |" in text and "| init:I |" in text
    assert "How the data were read" in text and "7 days starting on that date" in text
    assert "checks passed" in text and "What these numbers do not say" in text and rec["fit_record_sha256"] in text and rec["hashes"]["data"] in text
    assert "not a prediction interval" in text


def test_an_open_interval_is_shown_as_not_determined(rec):
    r = copy.deepcopy(rec)
    r["intervals"]["init:I"].update(lower_open=True, lower=1.0)
    text = "\n".join(FRP.section_markdown(r, lambda s: s))
    row = next(x for x in text.splitlines() if x.startswith("| init:I |"))
    assert "(open)" in row and "not determined by these data" in row


def test_a_not_decided_fit_says_so_in_the_section_and_in_the_overview(rec):
    r = copy.deepcopy(rec); r["label"] = "NOT DECIDED"; r["label_reasons"] = ["check failed: The gradient"]
    text = "\n".join(FRP.section_markdown(r, lambda s: f"`[{s}]`"))
    assert "`[NOT DECIDED]`" in text and "The fit is not decided" in text and "Treat the numbers below as unchecked" in text
    assert "Do not rely on the fitted values" in FRP.plain_statement(r)


def test_the_overview_statement_is_short_and_points_to_the_section(rec):
    s = FRP.plain_statement(rec)
    assert s.startswith("**Fitting to data.**") and "ESTIMATED" in s and "not that the model is true" in s and len(s) < 600 and "more fitted quantities" in s


def test_the_report_has_the_section_the_note_the_source_and_the_figure(run, rec):
    r, out = run
    md = open(os.path.join(out, "report.md"), encoding="utf-8").read()
    assert "## Fitting to data `[ESTIMATED]`" in md and "hold at the fitted values only" in md and "fitted (ESTIMATED)" in md and "![Data and fitted curve](fit.png)" in md
    assert os.path.getsize(os.path.join(out, "fit.png")) > 5000 and r["fit_fig"] == "fit.png"
    assert md.index("## Fitting to data") < md.index("## 11. Computational verification")


def test_the_views_show_the_section_where_planned_and_a_short_statement_in_the_overview(run):
    r, out = run
    html = open(os.path.join(out, "report.html"), encoding="utf-8").read()
    views = {v: html.split(f'<section class="view" data-view="{v}">', 2)[1].split("</section>")[0] for v in ("overview", "epidemiology", "mathematics", "everything")}
    assert "Fitting to data" in views["overview"] and "Checks on the fit" not in views["overview"]
    for v in ("epidemiology", "mathematics", "everything"):
        assert "Checks on the fit" in views[v] and "What these numbers do not say" in views[v]
    assert 'src="data:image/png;base64' in views["everything"]


def test_a_report_without_a_fit_has_none_of_it(tmp_path):
    r = R.run(T.sir_model(), str(tmp_path))
    md = open(os.path.join(str(tmp_path), "report.md"), encoding="utf-8").read()
    assert "Fitting to data" not in md and "ESTIMATED" not in md and "fit" not in r.get("fit_fig", "") and not os.path.exists(os.path.join(str(tmp_path), "fit.png"))
