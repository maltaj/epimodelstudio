"""A closed population has no endemic equilibrium. The symbolic solver must not invent one.

Before the fix, `_solve_elim` divided out infected variables and dropped any equation left with no state variable,
so a closed SEIR returned S = 0, E = gamma I / sigma, I free: not an equilibrium (dE/dt = -sigma E), and the
"endemic equilibrium has zero vector field" cross-check failed 0/12 and downgraded the result to NOT DECIDED.
"""
import sympy as sp
import epimodelstudio as E
from epimodelstudio import analysis as A, verify as V
from epimodelstudio.model import Model


def _closed_seir():
    return Model("SEIR closed", ["S", "E", "I", "R"], dict(beta=0.6, sigma=0.2, gamma=0.2),
                 [dict(src="S", dst="E", rate="beta*S*I", infection=True),
                  dict(src="E", dst="I", rate="sigma*E"),
                  dict(src="I", dst="R", rate="gamma*I")],
                 ["E", "I"], dict(S=0.99, E=0.0, I=0.01, R=0.0), t_end=200.0)


def test_closed_seir_has_no_symbolic_endemic_equilibrium():
    m = _closed_seir()
    wp = A.well_posedness(m)
    assert wp["closed"]
    sols, _, _ = A.endemic(m, wp["closed"])
    assert sols == []


def test_every_symbolic_endemic_point_is_an_equilibrium_on_closed_templates():
    # ebola_legrand used to return a point with S = 0 and dE/dt != 0
    for name in ["sir_closed", "ebola_legrand"]:
        m = E.TEMPLATES[name]()
        wp = A.well_posedness(m)
        assert wp["closed"], name
        sols, _, _ = A.endemic(m, wp["closed"])
        assert sols == [], name


def test_closed_seir_cross_check_does_not_fail_or_downgrade():
    m = _closed_seir()
    r = E.analyse(m)
    rows = {x["key"]: x for x in r["verif"]["rows"]}
    assert rows["endemic"]["status"] != V.FAIL
    assert V.status(r, "endemic", A.DERIVED) == A.DERIVED


def test_open_seir_still_finds_its_endemic_equilibrium():
    m = E.TEMPLATES["seir_demography"]()
    wp = A.well_posedness(m)
    sols, status, _ = A.endemic(m, wp["closed"])
    assert status == A.DERIVED and len(sols) == 1
    xs = [m.x[c] for c in m.compartments]
    sub = dict(m.pvals)
    pt = {x: sp.sympify(sols[0].get(x, x)).subs(sub) for x in xs}
    assert max(abs(float(m.rhs[c].subs(pt).subs(sub))) for c in m.compartments) < 1e-12
