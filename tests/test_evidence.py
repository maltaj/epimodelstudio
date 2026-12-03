"""Every library model carries an evidence record, and the record is internally consistent."""
import epimodelstudio as E
from epimodelstudio import evidence as EV, advisor as A


def test_every_template_has_a_record_and_no_extras():
    assert set(EV.EVIDENCE) == set(E.TEMPLATES)


def test_fields_are_valid():
    for n, r in EV.EVIDENCE.items():
        assert r["evidence"] in EV.KINDS, n
        assert r["followed"].strip(), n
        assert isinstance(r["reproduced"], list) and isinstance(r["notes"], str)
        assert EV.record(n)["evidence_label"] == EV.KINDS[r["evidence"]]


def test_same_means_followed_is_primary():
    for n, r in EV.EVIDENCE.items():
        if r["same"]:
            assert r["primary"] == r["followed"], n
        if r["primary"] is None:
            assert not r["same"], n
            assert not r["checked"], n  # nothing to have checked


def test_checked_requires_a_primary_source():
    for n, r in EV.EVIDENCE.items():
        if r["checked"]:
            assert r["primary"], n


def test_reviews_and_unfound_primaries_are_not_claimed_checked():
    for n in ("sir_demography", "seir_demography", "ross_macdonald", "anthrax", "sirs_diff_mortality", "malaria_sirs_tilahun"):
        assert not EV.EVIDENCE[n]["checked"], n


def test_advisor_suggestions_carry_the_evidence_record():
    out = A.recommend(dict(pathway="vector"))
    assert out["suggestions"]
    for s in out["suggestions"]:
        assert s["evidence"] == EV.record(s["name"])
