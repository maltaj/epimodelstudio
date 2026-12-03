"""The printed equations collect like terms; the analysis keeps using the original right-hand sides, and the two must be exactly equal."""
import pytest
import sympy as sp

import epimodelstudio as E


@pytest.mark.parametrize("name", sorted(E.TEMPLATES))
def test_collected_equations_equal_the_originals(name):
    m = E.TEMPLATES[name]()
    for c in m.compartments:
        assert sp.cancel(sp.together(m.display_rhs(c) - m.rhs[c])) == 0


def test_like_terms_are_collected():
    m = E.TEMPLATES["silal_slbi_treatment"]()
    txt = sp.latex(m.display_rhs("B"))
    assert txt.count("r_{2}") == 1          # B p r2 - B r2 appears once, factored, not as two terms


def test_unprovable_form_falls_back_to_the_original(monkeypatch):
    m = E.TEMPLATES["sir_closed"]()
    monkeypatch.setattr(sp, "cancel", lambda *_a, **_k: sp.Integer(1))      # pretend the check failed
    m.__dict__.pop("_display_rhs", None)
    assert m.display_rhs("I") == m.rhs["I"]
