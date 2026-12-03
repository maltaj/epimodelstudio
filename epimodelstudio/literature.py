"""Results that a library model's source paper states and proves, but that the tool does not reproduce.

They are never labelled DERIVED, CHECKED NUMERICALLY or NOT DECIDED: they are pointers to the literature, shown under their own heading. A statement is
shown only when
  (1) the model's equations, compartments, infected list and infection flags equal those of the library template (parameter values may differ), and
  (2) the conditions the paper attaches to the result hold at the model's current values (checked numerically here).
When (1) holds and (2) fails, the report says that the result does not apply at these values. When (1) fails nothing is shown.
Each statement records the paper's own wording of the result and where it stands there; the conditions are those printed with the theorem.
"""
import numpy as np

_HZS = "Hethcote, Zhien & Shengbing (2002), Math. Biosci. 180:141-160"
_EV = "Esteva & Vargas (1998), Math. Biosci. 150:131-151"
_KZ = "Kribs-Zaleta & Velasco-Hernandez (2000), Math. Biosci. 164:183-201"
_TE = "Tien & Earn (2010), Bull. Math. Biol. 72:1506-1533"
_CCH = "Chitnis, Cushing & Hyman (2006), SIAM J. Appl. Math. 67(1):24-45"

_SIGS = {}


def _sig(m):
    return (tuple(m.compartments), tuple((f.src, f.dst, f.rate, bool(f.infection)) for f in m.flows), tuple(m.infected))


def library_signature(name):
    if name not in _SIGS:
        from .templates import TEMPLATES
        _SIGS[name] = _sig(TEMPLATES[name]())
    return _SIGS[name]


def _inside_D(m):                  # the paper's invariant region: total population at most A/d
    return sum(float(m.init[c]) for c in m.compartments) <= float(m.parameters["A"]) / float(m.parameters["d"]) * (1 + 1e-9)


C_LE1 = ("the quarantine reproduction number Rq is at most 1", lambda m, R0: R0 <= 1)
C_GT1 = ("the quarantine reproduction number Rq is above 1", lambda m, R0: R0 > 1)
C_D = ("the initial state lies in the paper's region D (total population at most A/d)", lambda m, R0: _inside_D(m))
C_NODEATH_S = ("there are no disease-related deaths (alpha = 0)", lambda m, R0: float(m.parameters["alpha"]) == 0.0)
C_NODEATH_R = ("there are no disease-related deaths (alpha1 = alpha2 = 0)", lambda m, R0: float(m.parameters["alpha1"]) == 0.0 == float(m.parameters["alpha2"]))


def _dfe(thm, note=""):
    return dict(result="the disease-free equilibrium is globally asymptotically stable in D", where=thm, conds=[C_LE1, C_D], note=note)


def _endemic(thm, conds, note=""):
    return dict(result="all solutions with I > 0 approach the endemic equilibrium, which is globally asymptotically stable", where=thm, conds=conds, note=note)


STATEMENTS = {
    "siqs_mass_action": (_HZS, [_dfe("Theorem 2"), _endemic("Theorem 2", [C_GT1, C_D], "The printed Lyapunov function divides by alpha, so the proof as printed covers alpha > 0.")]),
    "siqs_standard": (_HZS, [_dfe("Theorem 3"), _endemic("Theorem 3", [C_GT1, C_NODEATH_S, C_D], "The paper states it only without disease deaths and expects it, without proof, with them.")]),
    "siqs_adjusted": (_HZS, [_dfe("Theorem 4"), _endemic("Theorem 4", [C_GT1, C_NODEATH_S, C_D], "The proof is omitted in the paper, as analogous to Theorem 3.")]),
    "siqr_mass_action": (_HZS, [_dfe("Theorem 5"), _endemic("Theorem 5", [C_GT1, C_D])]),
    "siqr_standard": (_HZS, [_dfe("Theorem 6"), _endemic("Theorem 6", [C_GT1, C_NODEATH_R, C_D], "Stated only without disease deaths.")]),
    "siqr_adjusted": (_HZS, [_dfe("Theorem 7"),
                             dict(result="the disease is uniformly persistent", where="Theorem 7", conds=[C_GT1])]),
    "dengue_esteva_vargas": (_EV, [
        dict(result="the disease-free equilibrium is globally asymptotically stable in the whole state region", where="Section 3, Lyapunov function (9), eq. (10)",
             conds=[("R0 is at most 1", lambda m, R0: R0 <= 1)], note=""),
        dict(result="the endemic equilibrium is globally asymptotically stable in the interior of the state region, and the whole region except the axis of "
                    "susceptible humans is its basin of attraction", where="Theorems 4.1 and 4.3 (competitive systems, compound matrices)",
             conds=[("R0 is above 1", lambda m, R0: R0 > 1)])]),
    "sis_vaccination": (_KZ, [
        dict(result="the disease-free equilibrium is globally asymptotically stable", where="Lemma 1",
             conds=[("R0 = beta/(mu+gamma) is below 1", lambda m, R0: float(m.parameters["beta"]) / (float(m.parameters["d"]) + float(m.parameters["gamma"])) < 1),
                    ("no newborns are vaccinated (alpha = 0, the paper's model (1))", lambda m, R0: float(m.parameters["alpha"]) == 0.0)], note=""),
        dict(result="the unique endemic equilibrium is the only attractor", where="Section 2.2, region (3) (Poincare-Bendixson)",
             conds=[("R(phi) is above 1", lambda m, R0: R0 > 1), ("no newborns are vaccinated (alpha = 0)", lambda m, R0: float(m.parameters["alpha"]) == 0.0)], note=""),
        dict(result="the disease-free equilibrium is the unique attractor, except when beta lies between beta_b and beta_0 and inequality (a) holds, where a locally stable "
                    "endemic equilibrium competes with it", where="Theorem 1",
             conds=[("R(phi) is below 1", lambda m, R0: R0 < 1), ("no newborns are vaccinated (alpha = 0)", lambda m, R0: float(m.parameters["alpha"]) == 0.0)], note=""),
    ]),
    "cholera_tien_earn": (_TE, [
        dict(result="the endemic equilibrium is globally asymptotically stable for every start in which the pathogen is present (Lyapunov function (24) and LaSalle's principle)",
             where="Proposition 3",
             conds=[("R0 is above 1", lambda m, R0: R0 > 1), ("births and deaths are present (mu > 0)", lambda m, R0: float(m.parameters["mu"]) > 0)], note=""),
        dict(result="in the limit of a tiny first infection, the proportion eventually infected solves Z = 1 - exp(-R0 Z), also with an initial pathogen load w0 in the water as in (28)",
             where="Proposition 4 and Remark 1",
             conds=[("R0 is above 1", lambda m, R0: R0 > 1), ("there are no births or deaths (mu = 0)", lambda m, R0: float(m.parameters["mu"]) == 0.0)], note=""),
    ]),
    "malaria_chitnis_2006": (_CCH, [
        dict(result="at least one endemic equilibrium exists for every value of R0 above 1", where="Theorems 4.1 and 4.2 (Rabinowitz global bifurcation theorem)",
             conds=[("R0 is above 1", lambda m, R0: R0 > 1)]),
        dict(result="the transcritical bifurcation at R0 = 1 is supercritical (forward): there is no endemic equilibrium for R0 just below 1", where="Theorem 4.3",
             conds=[("there is no disease-induced death (delta_h = 0)", lambda m, R0: float(m.parameters["delta_h"]) == 0.0)])]),
}


def applicable(m, name, R0):
    """For a library model name: (source, shown, unmet). `shown`: statements whose conditions all hold; `unmet`: (statement, failed conditions).
    ([], []) with source None when the model's structure differs from the library template (nothing may be claimed)."""
    if name not in STATEMENTS:
        return None, [], []
    src, items = STATEMENTS[name]
    if _sig(m) != library_signature(name):
        return None, [], []
    shown, unmet = [], []
    for it in items:
        bad = [t for t, fn in it["conds"] if not _ok(fn, m, R0)]
        if not bad:
            shown.append(it)
        elif not all(_regime(t) for t in bad):                 # a result about the other side of the threshold is simply not relevant: not listed
            unmet.append((it, bad))
    return src, shown, unmet


def _regime(text):
    return text.startswith(("R0 is", "R0 =", "R(phi) is", "the quarantine reproduction number"))


def _ok(fn, m, R0):
    try:
        return bool(fn(m, R0))
    except Exception:
        return False


def identify(m):
    """Library name whose structure the model has, or None (the template list is small; parameters are ignored)."""
    s = _sig(m)
    for name in STATEMENTS:
        if library_signature(name) == s:
            return name
    return None


def section_markdown(m, R0):
    """The report section (markdown), or '' when there is nothing to say."""
    name = identify(m)
    if name is None:
        return ""
    src, shown, unmet = applicable(m, name, R0)
    if not (shown or unmet):
        return ""
    L = ["\n## 12. Results stated in the source (not reproduced by this tool)\n",
         f"The equations of this model are those of {src}. The paper states the results below; they are **the authors' claims, not results of this tool**: "
         "the tool has not derived them and carries no DERIVED, CHECKED NUMERICALLY or NOT DECIDED label for them. They hold only while the model keeps "
         "the paper's equations and the paper's conditions are met; the conditions were checked at your current values.\n"]
    for it in shown:
        L.append(f"- **{it['where']}:** {it['result']}. Conditions (met): " + "; ".join(t for t, _ in it["conds"]) + "." + (f" Note: {it['note']}" if it.get("note") else ""))
    for it, bad in unmet:
        L.append(f"- **{it['where']}**, that {it['result']}, does not apply at these values: not met: " + "; ".join(bad) + ".")
    return "\n".join(L) + "\n"


def section_text(m, R0):
    """Plain lines for the LaTeX report: (heading intro, list of (where, result, conditions, applies))."""
    name = identify(m)
    if name is None:
        return None
    src, shown, unmet = applicable(m, name, R0)
    if not (shown or unmet):
        return None
    rows = [(it["where"], it["result"], "; ".join(t for t, _ in it["conds"]), True) for it in shown]
    rows += [(it["where"], it["result"], "; ".join(bad), False) for it, bad in unmet]
    return src, rows


def tiny_infected_note(m, any_fail):
    """Short note for the verification section when a check failed and the simulated infected fall far below one individual."""
    if not any_fail:
        return ""
    try:
        from . import analysis as A
        t, y = A.simulate(m, n=1500)
        idx = [m.compartments.index(c) for c in m.infected]
        inf = y[idx].sum(axis=0); tot = max(float(y.sum(axis=0).max()), 1e-300)
        k = int(np.argmax(inf))
        low = float(inf[k:].min()) / tot if k < len(inf) - 1 else 1.0
        if inf.max() > 0 and low < 1e-6:
            return ("\n**Why checks may fail here.** In this simulation the infected fall to about "
                    f"{low:.1e} of the population, far below one individual in any real population. After such a fall deterministic solvers disagree about when "
                    "the infection returns, and a check that compares solvers or balances the flows can fail. This points to a limit of the numerical "
                    "checks at these values, not necessarily to an error in the equations; the affected results are still downgraded.")
    except Exception:
        pass
    return ""
