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


def test_lam_is_displayed_as_lambda():
    """Python reserves `lambda`, so models name the parameter `lam`; the display must still show the Greek letter."""
    import sympy as sp
    from epimodelstudio import templates as T
    from epimodelstudio.symbols import tex, sym_tex
    assert sym_tex("lam") == r"\lambda"
    assert tex(sp.Symbol("lam") * sp.Symbol("I")) == r"I \lambda"
    ode = " ".join(T.TEMPLATES["sidarthe"]().latex_ode())
    assert r"\lambda" in ode and "lam" not in ode.replace(r"\lambda", "")
