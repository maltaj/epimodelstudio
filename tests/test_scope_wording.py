"""T20: the model file's scope field, and the early-growth wording naming who is counted."""
import pytest
import epimodelstudio as E
from epimodelstudio import repro, metrics
from epimodelstudio.validate import ModelError


def test_T20_scope_written_defaults_and_refused_when_unknown():
    m = E.TEMPLATES["sir_demography"]()
    doc = repro.model_to_doc(m)
    assert doc["scope"] == "population"
    old = {k: v for k, v in doc.items() if k != "scope"}
    assert repro.model_from_doc(old).hash == m.hash                    # files written before the field open unchanged
    with pytest.raises(ModelError, match="scope"):
        repro.model_from_doc({**doc, "scope": "within-host"})


def test_T20_scope_is_not_part_of_the_hash():
    m = E.TEMPLATES["sir_demography"]()
    assert repro.model_hash(m) == repro.model_hash(repro.model_from_doc({**repro.model_to_doc(m), "scope": "population"}))


def test_T20_growth_wording_names_who_is_counted():
    assert metrics._who(E.TEMPLATES["sir_demography"]()) == "individuals"
    assert "both populations" in metrics._who(E.TEMPLATES["ross_macdonald"]())
