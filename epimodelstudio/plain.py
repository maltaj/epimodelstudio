"""Plain-language layer: what the analysis says, in sentences a non-specialist can read, never more certain than the evidence.

Every sentence is built from the numbers and trust labels of the analysis (nothing is written by hand per model), and its wording
follows its label:
  DERIVED               -> stated plainly ("is", "can")
  CHECKED NUMERICALLY  -> hedged ("the numbers indicate", "in the simulation"), with the reason it is not a proof
  NOT DECIDED          -> "could not be decided"
A failed automatic cross-check anywhere puts a warning in front of the whole overview. Plain text only (no LaTeX, no markdown),
so the same sentences can be used in HTML, Markdown and LaTeX.
"""
import html
import re

import numpy as np

from . import analysis as A
from . import glossary as G
from .metrics import populations
from . import units as U
from . import verify as V

DERIVED, NUM, NODEC = A.DERIVED, A.NUM, A.NODEC
_RANK = {DERIVED: 2, NUM: 1, NODEC: 0}

BASIS = {DERIVED: "derived symbolically", NUM: "checked numerically at your parameter values (evidence, not a proof)", NODEC: "not decided"}


def weakest(*labels):
    return min(labels, key=lambda x: _RANK[x])


def _pt(key, label, text, see):
    return dict(key=key, label=label, text=text, basis=BASIS[label], see=see, terms=G.terms_for(re.sub(r"_\d+$", "", key)))


def _g(x, digits=3):
    """Number for a sentence: 3 significant digits, no exponent for ordinary sizes."""
    return f"{x:.{digits}g}"


def _pct(x):
    p = 100 * x
    return f"{p:.0f}%" if p >= 10 else f"{p:.1f}%" if p >= 1 else f"{p:.2g}%"


def _when(m, t):
    tu = U.time_words(m)
    return f"day {t:.0f}" if tu[0] == "day" else f"{tu[0]} {t:.3g}" if tu[0] != "time unit" else f"time {t:.3g}"


def _span(m, x):
    one, many = U.time_words(m)
    return f"{x:.3g} {many}" if abs(x - 1) > 1e-9 else f"1 {one}"


# ------------------------------------------------------------------------------------------------ the individual statements
def _spread(m, r):
    ng, R0 = r["ngm"], r["R0num"]
    lab = V.status(r, "R0", DERIVED if A.r0_exact(ng) else NUM)
    see = "Reproduction number (section 5)"
    if ng.get("zero"):
        t = ("A small outbreak cannot take off in this model, whatever the parameter values: new infections grow faster than in proportion to the "
             "number infected, so the usual threshold number (R0) does not apply. A large enough initial outbreak could still persist.")
        return _pt("spread", lab if lab != DERIVED else DERIVED, t if lab == DERIVED else "The numbers indicate that " + t[0].lower() + t[1:], see)
    what = "control reproduction number at the starting state" if r.get("free") else "reproduction number (R0)"
    core = f"the {what} is about {_g(R0)}"
    if lab == NODEC:
        return _pt("spread", lab, "Whether a small outbreak can grow could not be decided.", see)
    if len(populations(m)) > 1:        # hosts and vectors: one generation moves the infection to the other population, so a full round is R0 squared
        verdict = (f"so a small outbreak can grow: over one full round of transmission (to the other population and back) each infected individual is replaced by about {_g(R0 ** 2)} infected individuals of the same kind" if R0 > 1 else
                   "so a small outbreak should fade out: over one full round of transmission (to the other population and back) each infected individual is replaced by fewer than one infected individual of the same kind")
    else:
        verdict = ("so a small outbreak can grow: each infected person passes the infection on to about " + _g(R0) + " others at the start" if R0 > 1 else
                   "so a small outbreak should fade out: each infected person passes the infection on to fewer than one other person on average")
    if lab == DERIVED:
        return _pt("spread", lab, f"{core[0].upper() + core[1:]}, {verdict}.", see)
    return _pt("spread", lab, f"The numbers indicate that {core}, {verdict}. (Computed numerically; no closed form was derived.)", see)


def _speed(m, r, row):
    if row is None:
        return None
    lab, see = row["label"], "Outcome measures (section 9b)"
    if lab == NODEC:
        return _pt("speed", lab, "How fast the infection grows at the start could not be established.", see)
    rate, dbl = row.get("rate"), row.get("doubling")
    if rate is None:
        return None
    if dbl is not None:
        t = f"Early on, the number infected doubles about every {_span(m, dbl)}" + (" (in both the host and the vector population)." if len(populations(m)) > 1 else ".")
    elif rate > 0:
        t = "Early on, the infection oscillates rather than growing smoothly, so no doubling time exists."
    elif abs(rate) < 1e-9:
        t = "The model sits exactly at the threshold: the infection neither grows nor shrinks early on."
    else:
        t = f"The infection does not grow early on: it declines, halving about every {_span(m, np.log(2) / abs(rate))}."
    return _pt("speed", lab, "In a simulation, " + t[0].lower() + t[1:], see)


def _size(m, r, by):
    """Peak and total-infection statements: one pair per population (hosts and vectors are never added together)."""
    pts = []
    see = "Outcome measures (section 9b)"
    for k in range(1, 10):
        sfx = "" if k == 1 else f"_{k}"
        peak, attack = by.get("peak" + sfx), by.get("attack" + sfx)
        if peak is None and attack is None:
            break
        who = (peak or attack).get("group")
        of = f" among {who}" if who else ""
        pop = "of that group" if who else "of the population"
        ipop = "of that group's initial population" if who else "of the initial population"
        if peak is not None:
            lab = peak["label"]
            if lab == NODEC:
                pts.append(_pt("peak" + sfx, lab, f"The size and timing of the epidemic peak{of} could not be established.", see))
            elif peak.get("interior") and peak.get("prevalence") is not None:
                pts.append(_pt("peak" + sfx, lab, f"In the simulation, the number infected{of} peaks at about {_pct(peak['prevalence'])} {pop}, around {_when(m, peak['time'])}.", see))
            else:
                pts.append(_pt("peak" + sfx, lab, f"In the simulation there is no epidemic peak{of} within the simulated period: the number infected only falls, or is still rising at the end.", see))
        if attack is not None:
            lab = attack["label"]
            if lab == NODEC:
                pts.append(_pt("attack" + sfx, lab, f"The total number infected{of} could not be established.", see))
            else:
                pc = attack["per_capita"]
                if pc >= 1:        # births and re-infection can make the count exceed the initial population; say so instead of printing 369%
                    share = f"infections{of} add up to about {pc:.2g} times {ipop} (individuals are born and can be infected again, and each infection is counted)"
                else:
                    share = f"about {_pct(pc)} {ipop} is infected" if not who else f"about {_pct(pc)} {ipop} is infected"
                if attack.get("finished"):
                    t = f"In the simulation, the outbreak{of} runs its course: {share}" + (" in total (the final size)." if attack.get("closed") else " in total, counting every infection.")
                else:
                    t = f"In the simulation, the infection{of} is still active at the end of the simulated period: {share} so far, counting every infection. This is a running total, not a final size."
                pts.append(_pt("attack" + sfx, lab, t, see))
    return pts


def _longrun(m, r):
    inf_idx = [m.compartments.index(c) for c in m.infected]
    persists = float(np.sum(r["ee_num"][inf_idx])) > 1e-6
    see = "Endemic equilibrium (section 7)"
    pts = []
    if persists:
        lab = V.status(r, "endemic", r.get("ee_status", NUM)) if r.get("ee_sym") else NUM
        stab = r.get("ee_stab") or []
        if stab and all(e["stable"] for e in stab):
            tail = " and the population settles towards it" + (", through repeated waves rather than smoothly" if any(e["oscillatory"] for e in stab) else "")
        elif stab and not any(e["stable"] for e in stab):
            tail = ", but that steady state is unstable, so the numbers keep changing"
        else:
            tail = ""
        t = "In the long run the infection stays in the population (an endemic steady state)" + tail + "."
        pts.append(_pt("longrun", lab, t if lab == DERIVED else t.replace("In the long run", "In the long run, in the simulation,", 1), see))
        if stab:      # the long-run statement itself is numerical evidence about stability
            pts[-1]["label"] = weakest(lab, NUM); pts[-1]["basis"] = BASIS[pts[-1]["label"]]
            if pts[-1]["label"] != DERIVED and "in the simulation" not in pts[-1]["text"]:
                pts[-1]["text"] = pts[-1]["text"].replace("In the long run", "In the long run, in the simulation,", 1)
    else:
        pts.append(_pt("longrun", NUM, "In the simulation, starting from the given state, the infection dies out and does not settle at an endemic level.", see))
    for h in r.get("hopf", []):
        pts.append(_pt("hopf", NUM, f"Repeated waves (sustained oscillations) may appear if the parameter {h['param']} is near {_g(h['value'], 3)}; "
                       "this is a numerical sign only, and the size and stability of such cycles were not computed.", "Endemic equilibrium (section 7)"))
    return pts


def _bifurcation(m, r):
    bb = r.get("bb", {})
    see = "Bifurcation at R0 = 1 (section 7b)"
    if bb.get("ok") and bb.get("backward"):
        lab = NUM if bb["assumptions_ok"] else NODEC
        t = ("Caution: bringing the reproduction number just below 1 may not be enough to remove the infection. A stable endemic state can coexist "
             "with the disease-free state (a backward bifurcation), so control may have to go further.")
        return _pt("bifurcation", lab, t if lab == NODEC else "The numbers indicate this caution: " + t[len("Caution: "):], see)
    return None


def _control(m, r, row):
    pts = []
    see = "Outcome measures (section 9b)"
    if row is not None:
        lab = row["label"]
        if lab == NODEC:
            pts.append(_pt("herd", lab, "The herd-immunity threshold could not be established for this model.", see))
        elif row.get("value") is not None and r["R0num"] <= 1:
            pts.append(_pt("herd", lab, "No immunisation is needed to prevent a small outbreak from growing.", see))
        elif row.get("value") is not None:
            t = f"To stop a small outbreak from growing, roughly {_pct(row['value'])} of the susceptible group would need to be immune (the herd-immunity threshold)."
            pts.append(_pt("herd", lab, t if lab == DERIVED else "The numbers indicate that, to stop a small outbreak from growing, roughly "
                           f"{_pct(row['value'])} of the susceptible group would need to be immune (the herd-immunity threshold).", see))
    top = sorted(r["sens"].items(), key=lambda kv: -abs(kv[1][1]))[:2]
    if top and not r["ngm"].get("zero"):
        lab = V.sens_label(r)
        bits = []
        for k, (_, v) in top:
            nm = (getattr(m, "param_info", {}) or {}).get(k, {}).get("label") or k
            bits.append(f"{nm}" if nm == k else f"{nm} [{k}]")
        t = "The reproduction number is most sensitive to " + " and ".join(bits) + f": a 10% increase in the first {'raises' if top[0][1][1] > 0 else 'lowers'} it by about " \
            f"{abs(top[0][1][1]) * 10:.0f}%."
        pts.append(_pt("sensitivity", lab, t if lab == DERIVED else "The numbers indicate that " + t[0].lower() + t[1:], "R0 sensitivity (section 8)"))
    return pts


# ------------------------------------------------------------------------------------------------ the whole layer
def plain(m, r):
    """dict(headline, points, cautions, trust). Every statement is derived from r and carries its label."""
    by = r.get("metrics", {}).get("by_key", {})
    pts = [_spread(m, r)]
    for p in (_speed(m, r, by.get("growth")),):
        if p: pts.append(p)
    pts += _size(m, r, by)
    pts += _longrun(m, r)
    b = _bifurcation(m, r)
    if b: pts.append(b)
    pts += _control(m, r, by.get("hit"))

    vr = r.get("verif") or {}
    failed = bool(vr.get("any_fail"))
    spread = pts[0]
    lead = [p for p in pts if p["key"] in ("spread", "attack")]            # the first population only: hosts, then vectors in the table
    bif = [p for p in pts if p["key"] == "bifurcation"]
    lead += bif                      # a backward bifurcation qualifies the first sentence, so it belongs next to it
    lab = weakest(*[p["label"] for p in lead])
    head = " ".join(p["text"] for p in lead)
    if failed:
        head = "Warning: some of the tool's automatic cross-checks failed, so treat the statements below with caution. " + head
    lab = NODEC if failed and lab != NODEC else lab

    cautions = []
    if failed:
        cautions.append("Some automatic cross-checks failed; the results they cover were downgraded to not decided (see Computational verification).")
    for p in pts:
        if p["label"] == NODEC and p["key"] not in ("spread", "herd"):
            cautions.append(p["text"])
    if spread["label"] == NODEC:
        cautions.append(spread["text"])
    n_num = sum(p["label"] == NUM for p in pts)
    if n_num:
        cautions.append(f"{n_num} of the {len(pts)} statements above are numerical evidence at your parameter values and starting state; "
                        "they are not proofs and may change if those numbers change.")
    if any(p["key"] == "longrun" and "stays in the population" in p["text"] for p in pts):
        cautions.append("Whether the population reaches the endemic state from every starting state (global stability) is not derived by this tool.")
    nw = len(m.warnings) + len(getattr(m, "dfe_notes", []))
    if nw:
        cautions.append(f"{nw} model warning(s) point to possible mistakes in the model definition (see Model checks); check them before relying on these results.")
    if getattr(m, "time_unit", "unspecified") == "unspecified":
        cautions.append("No time unit was declared, so times are in the model's own unit and cannot be read as days or years.")

    cnt = {k: sum(p["label"] == k for p in pts) for k in (DERIVED, NUM, NODEC)}
    trust = (f"Of {len(pts)} statements: {cnt[DERIVED]} derived, {cnt[NUM]} checked numerically, {cnt[NODEC]} not decided."
             + (f" Automatic cross-checks: {sum(x['status'] == V.PASS for x in vr['rows'])} of {sum(x['status'] != V.SKIP for x in vr['rows'])} passed." if vr.get("rows") else ""))
    used = []
    for p in pts:
        used += [t for t in p["terms"] if t not in used]
    used += [t for t in ("trust_labels", "cross_checks") if t not in used]
    return dict(headline=head, headline_label=lab, points=pts, cautions=cautions, trust=trust, terms=used)


def _safe(s):
    """Sentences can contain text the user typed (parameter labels, warnings): make them safe for Markdown that becomes HTML."""
    return html.escape(s, quote=False).replace("|", "\\|").replace("\n", " ")


def overview_markdown(m, r, badge):
    """The Overview panel as Markdown. `badge` formats a label (the caller's own formatting)."""
    pl = plain(m, r)
    S = ["## What this analysis says\n", _safe(pl["headline"]) + " " + badge(pl["headline_label"]) + "\n"]
    S.append("| Finding | How sure |\n|---|---|")
    for p in pl["points"]:
        S.append(f"| {_safe(p['text'])} | {badge(p['label'])} {p['basis']} |")
    S.append("\n" + pl["trust"] + "\n")
    if pl["cautions"]:
        S.append("### Read with care\n")
        S += [f"- {_safe(c)}" for c in pl["cautions"]]
        S.append("")
    return "\n".join(S)
