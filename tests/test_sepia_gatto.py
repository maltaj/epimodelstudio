"""T26  SEPIA model, Gatto et al. (2020), PNAS 117(19):10484-10491, eq. [1], one community (the tool has no 107-province mobility network).

Read on 18 Nov 2026 (text layer; equations checked on the page image). Printed and reproduced: system [1] (nine compartments), the force of infection with
denominator S+E+P+I+A+R, the Table 2 timescales, the fixed values of the Methods (sigma 0.25, zeta 0.4, gammaQ = gammaI = gammaH, gammaA = 2 gammaI,
alphaH = alphaI) and the ratios betaA/betaP = 0.033, betaI/betaA = 1.03.
Findings: (1) the printed equation for R has no recovery term gammaQ Q although Q leaves at rate gammaQ and the text says that people who recover populate R;
as printed, the model loses people. The template adds the flow Q -> R. (2) The printed R0 = rho(G_P + G_I + G_A), G_I = betaI C/(eta+gammaI+alphaI), G_A = betaA C/gammaA
has no weights sigma and 1 - sigma for the two routes after the presymptomatic stage; for one community that formula gives about 4.09 at the template's
defaults, while the next-generation matrix of system [1] gives 3.60 (the paper's SI Appendix, which defines the matrices in full, was not available).
(3) The upper confidence bound of betaA/betaP in Table 2 (0.0036) is below the median 0.033, so it is a typo (0.036 probably).
"""
import numpy as np, sympy as sp
import epimodelstudio as E
from epimodelstudio import analysis as A

NAME = "sepia_gatto"


def R0_closed(P, sigma_weights=True):
    x = P["eta"] + P["gammaI"] + P["alphaI"]
    s = P["sigma"] if sigma_weights else 1.0
    t = 1 - P["sigma"] if sigma_weights else 1.0
    return P["betaP"] / P["deltaP"] + s * P["betaI"] / x + t * P["betaA"] / P["gammaA"]


def test_T26_defaults_are_table_2_and_the_fixed_values():
    P = E.TEMPLATES[NAME]().parameters
    for k, v in dict(deltaE=1 / 3.32, deltaP=1 / 0.75, eta=1 / 4.05, gammaI=1 / 14.32, alphaI=1 / 24.23).items():
        assert abs(P[k] - v) / v < 2e-6
    assert abs(P["betaA"] / P["betaP"] - 0.033) < 2e-5 and abs(P["betaI"] / P["betaA"] - 1.03) < 1e-3
    assert P["sigma"] == 0.25 and P["zeta"] == 0.4
    assert P["gammaQ"] == P["gammaI"] == P["gammaH"] and abs(P["gammaA"] - 2 * P["gammaI"]) < 1e-12 and P["alphaH"] == P["alphaI"]


def test_T26_R0_is_3_60_and_equals_the_hand_formula():
    m = E.TEMPLATES[NAME](); d, free = A.dfe(m); ng = A.ngm(m, d)
    val = {**m.parameters, "S": 1.0, "R": 0.0}
    R0 = float(ng["R0"].subs({sy: val[sy.name] for sy in ng["R0"].free_symbols}))
    assert abs(R0 - 3.60) < 2e-3 and abs(R0 - R0_closed(m.parameters)) < 1e-9


def test_T26_printed_R0_without_sigma_weights_differs():
    m = E.TEMPLATES[NAME]()
    printed = R0_closed(m.parameters, sigma_weights=False)
    assert 4.0 < printed < 4.2 and abs(printed / R0_closed(m.parameters) - 1) > 0.1


def test_T26_printed_R_equation_loses_people_and_the_template_does_not():
    m = E.TEMPLATES[NAME](); P = m.parameters
    n = len(m.flows)
    # total derivative with the template's flows: zero (closed, no births)
    x = np.array([5.0e7, 1e4, 2e4, 3e4, 4e4, 5e4, 6e4, 7e4, 8e4]); xs = dict(zip(m.compartments, x))
    ev = lambda r: float(sp.sympify(r, locals={**{c: sp.Symbol(c) for c in m.compartments}, **{k: v for k, v in P.items()}}).subs({sp.Symbol(c): xs[c] for c in xs}))
    tot = 0.0
    for f in m.flows:
        r = ev(f.rate); tot += (r if f.dst else 0) - (r if f.src else 0)
    assert abs(tot) < 1e-6
    # printed R: gammaI I + gammaA A + gammaH H (no gammaQ Q): its sum with the other printed equations changes by -gammaQ Q
    printed_loss = -P["gammaQ"] * xs["Q"]
    assert printed_loss < 0 and abs(printed_loss) > 1.0


def test_T26_zeta_splits_isolation_and_infection_flow_is_frequency_dependent():
    m = E.TEMPLATES[NAME]()
    fl = {(f.src, f.dst): f.rate for f in m.flows}
    assert fl[("I", "Q")] == "zeta*eta*I" and fl[("I", "H")] == "(1-zeta)*eta*I" and fl[("P", "I")] == "sigma*deltaP*P"
    assert "S+E+P+I+A+R" in fl[("S", "E")]                                # H, Q and D are outside the contact pool


def test_T26_simulation_and_all_checks_pass(tmp_path):
    m = E.TEMPLATES[NAME](); r = E.run(m, str(tmp_path))
    assert abs(r["R0num"] - 3.60) < 2e-3
    rows = r["verif"]["rows"]
    assert not [x for x in rows if x["status"] == "fail"]
    g = r["metrics"]["by_key"]
    assert g["growth"]["rate"] > 0.3 and 1.0 < g["growth"]["doubling"] < 2.5          # fast spread of the unmitigated model (paper: R0 3.60, short serial interval)
    assert g["attack"]["closed"] is True
