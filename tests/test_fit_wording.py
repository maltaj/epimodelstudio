"""Wording of everything a researcher reads about a fit (fitting, step 8d): what the label claims, what the intervals and the band are, what is not modelled."""
import os
import re

import pytest

from epimodelstudio import cite as CITE, fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_record as FR, fit_region as RG, fit_ident as ID, fit_report as FRP, glossary as G, report as R
import test_fit_profile as T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMITS = open(os.path.join(ROOT, "web", "src", "components", "Limits.jsx"), encoding="utf-8").read()
OVERCLAIM = re.compile(r"\b(proves?|proven|validated|validates|confirms|forecasts?|guarantees?)\b|\bpredicts?\b|\bis the true (value|model|rate)\b", re.IGNORECASE)


@pytest.fixture(scope="module")
def rec():
    ll = FO.Likelihood(T.sir_model(), T.DATA, T.SPEC)
    fit = OPT.fit(ll, dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, initial={"I": dict(min=1, max=1000, start=10)}, n_starts=3, seed=1))
    return FR.build(fit, PR.profile(fit), RG.sample_region(fit, n_sets=10), ID.identify_fit(fit, n_points=3))


@pytest.fixture(scope="module")
def run(rec, tmp_path_factory):
    d = str(tmp_path_factory.mktemp("w"))
    return R.run(T.sir_model(), d, fit=rec), d


def fit_texts(rec):
    out = {"statement": rec["statement"], "limitations": " ".join(rec["limitations"]), "sentences": " ".join(rec["sentences"]), "section": "\n".join(FRP.section_markdown(rec, lambda s: s)),
           "overview": FRP.plain_statement(rec), "note": FRP.NOTE, "methods": CITE.fit_methods(rec)}
    for i in FRP.GLOSSARY_IDS:
        e = G.BY_ID[i]; out["glossary:" + i] = " ".join(e[k] for k in ("short", "example", "matters", "formal"))
    out["limits"] = LIMITS.split('["Fitting to data", [')[1].split('["Models taken from papers"')[0]
    return out


def test_no_text_about_a_fit_overclaims(rec):
    for name, text in fit_texts(rec).items():
        text = re.sub(r"not that [^.;]*", "", text.replace("prediction interval", ""))          # what the text says it does NOT claim is allowed
        assert not OVERCLAIM.search(text), (name, OVERCLAIM.search(text).group(0))


def test_every_statement_of_the_label_says_what_it_does_not_claim(rec, run):
    r, _ = run
    for name, text in (("statement", rec["statement"]), ("glossary", G.BY_ID["estimated"]["matters"]), ("limits", fit_texts(rec)["limits"]), ("methods", CITE.fit_methods(rec))):
        assert re.search(r"not that the model is (true|correct)", text), name
    assert "not that the model is true" in FRP.plain_statement(rec)


def test_no_estimate_is_stated_without_its_interval_or_a_statement_that_it_is_not_determined(rec):
    for s in rec["sentences"]:
        assert "interval" in s or "not determined" in s, s
    for line in FRP.plain_statement(rec).split("\n"):
        if "ESTIMATED at" in line:
            assert "interval" in line or "not determined" in line, line


def test_the_methods_paragraph_names_the_method_and_what_it_leaves_out(rec):
    t = CITE.fit_methods(rec)
    for must in ("maximum likelihood", "profile-likelihood", "not determined", "not a prediction interval", "not a proof of structural identifiability",
                 "Reporting delays and seasonality were not modelled", rec["label"], rec["hashes"]["data"][:16]):
        assert must in t, must


def test_the_limits_page_covers_what_is_not_built_or_not_claimed():
    lim = LIMITS.split('["Fitting to data", [')[1].split('["Models taken from papers"')[0]
    for must in ("reporting delays", "seasonality", "several regions", "long-format", "not a prediction interval", "not a profile interval", "not a proof of structural identifiability",
                 "mean lengths", "no default", "hold at the fitted values only", "NOT DECIDED", "not determined"):
        assert must in lim, must
    assert "does not fit them to data" not in LIMITS


def test_a_report_made_with_a_fit_cites_the_method_and_defines_the_terms(run):
    r, d = run
    md = open(os.path.join(d, "report.md"), encoding="utf-8").read()
    assert "profile-likelihood" in md and "Raue" in md
    for i in FRP.GLOSSARY_IDS:
        assert G.BY_ID[i]["term"] in md
    cite = open(os.path.join(d, "how_to_cite.txt"), encoding="utf-8").read()
    assert "Raue A" in cite and "maximum likelihood" in cite


def test_without_a_fit_the_methods_text_and_glossary_are_unchanged(tmp_path):
    d = str(tmp_path / "p"); R.run(T.sir_model(), d)
    cite = open(os.path.join(d, "how_to_cite.txt"), encoding="utf-8").read()
    md = open(os.path.join(d, "report.md"), encoding="utf-8").read()
    assert "maximum likelihood" not in cite and "Raue" not in cite and "Profile-likelihood interval" not in md and "Uncertainty band" not in md


def test_the_limits_page_states_what_the_data_screen_does_not_do_or_keep():
    flat = " ".join(LIMITS.split())
    for needle in ("spread into separate columns first", "kept by the server for a limited time", "keeps the fit record, with the data inside it, but not the report",
                   "saved automatically for the model only"):
        assert needle in flat, needle


def test_the_identifiability_term_says_it_is_local_and_not_a_proof_and_travels_with_a_fit_report():
    from epimodelstudio import glossary as G, fit_report as FR
    e = G.BY_ID["identifiability"]
    text = " ".join(str(v) for v in e.values())
    assert "not a proof" in text and "noise parameters" in text
    assert "identifiability" in FR.GLOSSARY_IDS
