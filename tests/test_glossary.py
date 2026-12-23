"""The glossary: complete entries, links from findings, section in the report, and the API route."""
import re
import pytest
import epimodelstudio as E
from epimodelstudio import glossary as G, plain as PL

AGREED_TERMS = {
    "compartment", "flow", "parameter", "open_closed", "demography", "infected_compartment", "vector_host",
    "force_of_infection", "incidence", "r0", "ngm", "re", "herd_immunity",
    "dfe", "endemic", "local_stability", "routh_hurwitz", "global_stability", "lyapunov",
    "bifurcation", "backward_bifurcation", "bistability", "hopf",
    "final_size", "peak", "sensitivity", "trust_labels", "cross_checks",
}


FIT_TERMS = {"estimated", "profile_interval", "fit_band", "identifiability"}            # added with fitting to data (0.12.0)


def test_the_agreed_28_terms_and_the_four_fitting_terms_are_present_exactly_once():
    ids = [e["id"] for e in G.GLOSSARY]
    assert len(AGREED_TERMS) == 28 and len(ids) == len(set(ids)) == 32 and set(ids) == AGREED_TERMS | FIT_TERMS


@pytest.mark.parametrize("e", G.GLOSSARY, ids=lambda e: e["id"])
def test_every_entry_is_complete_and_readable(e):
    assert isinstance(e["term"], str) and len(e["term"].strip()) >= 4 and e["level"] in ("plain", "technical")
    for k in ("short", "example", "matters", "formal"):
        assert isinstance(e[k], str) and len(e[k].strip()) > 15, (e["id"], k)
    assert e["refs"] and all(len(r) > 20 for r in e["refs"])
    assert len(e["short"]) <= 220 and e["short"].rstrip().endswith(".")
    assert "`" not in e["formal"]                                    # shown inside a code span in the report


def test_related_terms_exist_and_every_finding_kind_has_help():
    for key, ids in G.RELATED.items():
        assert all(i in G.BY_ID for i in ids), key
    for k in ("spread", "attack", "peak", "longrun", "bifurcation", "hopf", "herd", "sensitivity"):
        assert G.terms_for(k), k


def test_trust_label_entry_says_only_what_the_labels_guarantee():
    e = G.BY_ID["trust_labels"]; text = e["example"] + e["matters"] + e["formal"]
    for lab in ("DERIVED", "CHECKED NUMERICALLY", "NOT DECIDED"):
        assert lab in text
    assert "never shown as proof" in e["matters"].lower() or "never shown as proof" in text.lower()
    g = G.BY_ID["global_stability"]
    assert "not a proof" in g["matters"] and "only when a known criterion applies" in g["matters"]


@pytest.fixture(scope="module")
def results():
    from epimodelstudio import report as R
    m = E.TEMPLATES["sir_demography"]() if "sir_demography" in E.TEMPLATES else E.TEMPLATES[sorted(E.TEMPLATES)[0]]()
    r = E.analyse(m) if hasattr(E, "analyse") else None
    return m, r


def test_findings_carry_valid_term_ids_and_the_list_of_terms_used(results):
    m, r = results
    if r is None: pytest.skip("no analyse entry point")
    p = PL.plain(m, r)
    assert p["terms"] and all(t in G.BY_ID for t in p["terms"]) and "trust_labels" in p["terms"]
    assert all(all(t in G.BY_ID for t in pt["terms"]) for pt in p["points"])
    assert "r0" in p["terms"]


def test_report_ends_with_terms_used_in_every_view(results, tmp_path):
    from epimodelstudio import report as R
    m, r = results
    if r is None: pytest.skip("no analyse entry point")
    from epimodelstudio import repro as RP
    r = dict(r); r["record"] = RP.run_record(m, r)
    blocks = R.build_blocks(m, r, {}, str(tmp_path))
    used = PL.plain(m, r)["terms"]
    for view in R.VIEWS:
        md = R._assemble(blocks, view)
        assert "## Terms used in this report" in md, view
        tail = md.split("## Terms used in this report")[1]
        want = [i for i in used if view in ("mathematics", "everything") or G.BY_ID[i]["level"] == "plain"]
        assert want and all(G.BY_ID[i]["term"] in tail for i in want), view
        if view in ("overview", "epidemiology"):                       # plain views carry no derivation vocabulary
            assert all(G.BY_ID[i]["term"] not in tail for i in G.TECHNICAL), view
        assert md.rstrip().endswith("."), view                         # nothing after the glossary
    md = R._assemble(blocks, "overview")



def test_api_serves_the_glossary(tmp_path):
    from tests.test_api import make
    c, app = make(tmp_path)
    try:
        r = c.get("/api/glossary")
        assert r.status_code == 200 and len(r.json()) == 32
        assert {e["id"] for e in r.json()} == AGREED_TERMS | FIT_TERMS and all(e["refs"] for e in r.json())
    finally:
        app.state.store.shutdown()
