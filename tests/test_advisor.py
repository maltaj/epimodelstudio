import pytest
from epimodelstudio import advisor as A, templates as T, glossary as G


def names(ans):
    return [s["name"] for s in A.recommend(ans)["suggestions"]]


def test_every_template_has_a_profile_and_every_profile_a_template():
    assert set(A.PROFILES) == set(T.TEMPLATES)


def test_questions_are_well_formed_and_reference_real_glossary_terms():
    qs = A.questions()
    assert len(qs) >= 5
    for q in qs:
        assert q["text"].endswith("?") and len(q["options"]) >= 2 and q["terms"]
        assert all(t in G.BY_ID for t in q["terms"])
        assert len({o["value"] for o in q["options"]}) == len(q["options"])


@pytest.mark.parametrize("ans,top", [
    (dict(pathway="direct", latent="none", immunity="lifelong", population="closed"), "sir_closed"),
    (dict(pathway="direct", latent="none", immunity="lifelong", population="open"), "sir_demography"),
    (dict(pathway="direct", latent="short", immunity="lifelong", population="open"), "seir_demography"),
    (dict(pathway="direct", latent="staged", immunity="lifelong", population="open"), "erlang_seir"),
    (dict(pathway="direct", immunity="none", vaccine="yes", population="open"), "sis_vaccination"),
    (dict(pathway="both", immunity="lifelong"), "cholera_tien_earn"),
    (dict(pathway="environment", immunity="none"), "anthrax"),
    (dict(pathway="vector", latent="short", immunity="temporary"), "malaria_chitnis_2006"),
    (dict(pathway="direct", latent="none", immunity="temporary", features=["oscillation"]), "sirs_nonlinear_hopf"),
])
def test_clear_descriptions_put_the_expected_model_first(ans, top):
    assert names(ans)[0] == top


def test_vector_answers_never_suggest_direct_models():
    got = names(dict(pathway="vector"))
    assert got and all(T.TEMPLATES[n]().name and A.PROFILES[n]["pathway"] == {"vector"} for n in got)


def test_every_suggestion_explains_itself_and_is_a_real_template():
    r = A.recommend(dict(pathway="vector", latent="none", immunity="partial", features=["backward"]))
    assert 1 <= len(r["suggestions"]) <= 3
    for s in r["suggestions"]:
        assert s["name"] in T.TEMPLATES and s["matches"] and s["matched"] == len(s["matches"]) <= s["asked"]
        assert all(t in G.BY_ID for t in s["terms"]) and s["source"]


def test_differences_say_what_to_edit():
    r = A.recommend(dict(pathway="direct", latent="short", immunity="lifelong", population="closed"))
    top = next(s for s in r["suggestions"] if s["name"] == "seir_demography")
    assert any("births and deaths" in d for d in top["differences"])


def test_no_answers_and_skipped_answers_give_no_suggestions():
    for ans in ({}, dict(pathway="skip"), dict(features=[])):
        r = A.recommend(ans)
        assert r["suggestions"] == [] and r["asked"] == 0 and "at least one" in r["note"]


def test_contradictory_answers_say_so_instead_of_guessing():
    r = A.recommend(dict(pathway="vector", population="closed", immunity="lifelong", latent="staged", vaccine="yes",
                         features=["reinfection", "oscillation"]))
    assert len(r["suggestions"]) <= 3
    assert all(s["differences"] for s in r["suggestions"])           # nothing fits perfectly, and each suggestion says why
    if not r["suggestions"]:
        assert "SIR" in r["note"]


def test_ranking_is_deterministic():
    a = dict(pathway="direct", immunity="temporary")
    assert names(a) == names(a)


@pytest.mark.parametrize("bad", [dict(nope="x"), dict(pathway="teleport"), dict(pathway=3), dict(features="saturation"),
                                 dict(features=["saturation", "magic"]), [], "x"])
def test_bad_answers_are_rejected_with_a_readable_message(bad):
    with pytest.raises(ValueError) as e:
        A.recommend(bad)
    assert len(str(e.value)) > 10


def test_journal_version_of_the_malaria_model_ranks_before_its_thesis_variant():
    got = names(dict(pathway="vector", latent="short", immunity="temporary"))
    assert got[:2] == ["malaria_chitnis_2006", "malaria_chitnis"]
