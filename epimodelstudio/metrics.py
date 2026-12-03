"""Outcome measures a reader asks for first: early growth and doubling time, epidemic peak, total infections, herd-immunity threshold.

Each measure carries (a) the conditions under which it means what it says, (b) an independent cross-check, (c) a trust label.
A failed cross-check downgrades the measure to NOT DECIDED, the same rule as everywhere else in the tool.
All quantities are in the model's own units (time unit and population unit as entered); nothing here assumes days or people.
"""
import re

import numpy as np
import sympy as sp
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar

from . import analysis as A
from . import settings as ST
from . import units as U

PASS, FAIL, SKIP = "pass", "FAIL", "skipped"
M = ST.METRICS


def _chk(name, status, detail):
    return dict(name=name, status=status, detail=detail)


def _row(key, name, label, text, conditions, checks, value=None, **extra):
    return dict(key=key, name=name, label=label, text=text, conditions=conditions, checks=checks, value=value, **extra)


def _idx(m):
    return [m.compartments.index(c) for c in m.infected]


def _who(m):
    """Who is counted in the early-growth sentence: one population, or both populations of a host-vector model (the rate is the same in both)."""
    return "individuals in both populations (the rate is the same in each)" if len(populations(m)) > 1 else "individuals"


def populations(m):
    """Groups of compartments that exchange individuals (connected by flows between compartments) and contain an infected compartment,
    in the order of m.compartments. Hosts and vectors form two groups; a lone compartment with no flows to other compartments (bacteria, spores) is not a population.
    A model with one group (the usual case) is measured as a whole, exactly as before."""
    parent = {c: c for c in m.compartments}

    def find(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]; c = parent[c]
        return c
    for f in m.flows:
        if f.src is not None and f.dst is not None:
            parent[find(f.src)] = find(f.dst)
    groups = {}
    for c in m.compartments:
        groups.setdefault(find(c), []).append(c)
    return [g for g in groups.values() if len(g) > 1 and any(c in m.infected for c in g)]      # a lone compartment (bacteria, spores) is not a population


# ------------------------------------------------------------------ 1. early growth rate and doubling time
def _growth_check(m, r, FmV, k, rate):
    """Independent check: start at the disease-free state plus a tiny seed along the leading eigenvector, integrate the FULL nonlinear
    system, and measure the slope of log(infected) while the infection is still rare."""
    w, V = np.linalg.eig(FmV)
    vec = V[:, k].real
    if np.any(vec < -1e-12 * np.max(np.abs(vec))) and np.any(vec > 1e-12 * np.max(np.abs(vec))):
        return _chk("Early growth measured in a simulation", SKIP, "leading eigenvector has mixed signs; not simulated")
    vec = np.abs(vec) / np.sum(np.abs(vec))
    d = np.array(r["dfe_num"], dtype=float)
    scale = float(np.sum(np.abs(d))) or 1.0
    idx = _idx(m)
    y0 = d.copy(); y0[idx] = M["growth_seed_scale"] * scale * vec
    _, fun = A.lam_rhs(m)
    T = np.log(M["growth_factor"]) / abs(rate)
    ts = np.linspace(0.3 * T, T, 60)
    s = solve_ivp(fun, (0, T), y0, method="LSODA", t_eval=ts, rtol=1e-11, atol=1e-30)
    tot = s.y[idx].sum(axis=0)
    if not s.success or np.any(tot <= 0):
        return _chk("Early growth measured in a simulation", SKIP, "integration did not complete in the linear regime")
    slope = float(np.polyfit(s.t, np.log(tot), 1)[0])
    ok = abs(slope - rate) <= M["growth_tol"] * abs(rate)
    return _chk("Early growth measured in a simulation", PASS if ok else FAIL,
                f"simulated slope {slope:.5g} vs eigenvalue {rate:.5g} (tolerance {100 * M['growth_tol']:.0f}%)")


def growth(m, r):
    FmV = np.array((r["ngm"]["F"] - r["ngm"]["V"]).subs({**m.pvals, **{m.x[c]: m.init[c] for c in m.compartments}}).evalf(), dtype=float)
    ev = np.linalg.eigvals(FmV)
    k = int(np.argmax(ev.real)); lead = ev[k]; rate = float(lead.real)
    cond = ["Describes the first phase only, while the infection is rare and the susceptible pool is untouched (linearisation at the disease-free state).",
            "It is the leading eigenvalue of $F-V$; the doubling time is $\\ln 2 / r$."]
    if abs(lead.imag) > 1e-9 * max(1.0, abs(lead.real)):
        return _row("growth", "Early growth", A.NUM,
                    f"The leading eigenvalue is complex ($r \\approx {rate:.4g} {lead.imag:+.3g}i$): early growth is oscillatory, so a doubling time is not defined.",
                    cond, [], value=rate, rate=rate, doubling=None)
    if abs(rate) < M["growth_min_rate"]:
        return _row("growth", "Early growth", A.NUM, f"The early growth rate is essentially zero ($r \\approx {rate:.2g}$): the model sits at the threshold.",
                    cond, [], value=rate, rate=rate, doubling=None)
    try:
        chk = _growth_check(m, r, FmV, k, rate)
    except Exception as e:
        chk = _chk("Early growth measured in a simulation", SKIP, f"not run ({type(e).__name__})")
    lab = A.NODEC if chk["status"] == FAIL else A.NUM
    if rate > 0:
        dbl = float(np.log(2) / rate)
        text = f"Early exponential growth rate $r \\approx {rate:.4g}$ {U.per_time(m)}: the number of infected {_who(m)} doubles about every ${dbl:.3g}$ {U.time_words(m)[1]} while the infection is rare."
    else:
        dbl = None
        text = f"No early growth: the infection declines at rate ${abs(rate):.4g}$ {U.per_time(m)} (halving time about ${np.log(2) / abs(rate):.3g}$ {U.time_words(m)[1]})."
    return _row("growth", "Early growth", lab, text, cond, [chk], value=rate, rate=rate, doubling=dbl)


# ------------------------------------------------------------------ 2 & 3. peak and total infections (one pass over the simulation)
def _run(m, method, rtol, atol, with_cum, cum_groups=None):
    """Integrate. With `with_cum`, extra states hold the running count of new infections: one for all infection flows, or (cum_groups = list
    of compartment lists) one per group, counting the infection flows that end in that group."""
    xs, fun = A.lam_rhs(m)
    inf = [(f, e) for f, e in zip(m.flows, m.fluxes) if f.infection]
    if with_cum:
        sets = [None] if not cum_groups else cum_groups
        fls = [sp.lambdify(xs + list(m.p.values()), sum([e for f, e in inf if g is None or f.dst in g] or [0]), "numpy") for g in sets]
        pv = [m.parameters[k] for k in m.p]
        n = len(m.compartments)
        def aug(t, y): return np.concatenate([fun(t, y[:n]), [float(fl(*y[:n], *pv)) for fl in fls]])
        y0 = [m.init[c] for c in m.compartments] + [0.0] * len(sets)
        s = solve_ivp(aug, (0, m.t_end), y0, method=method, rtol=rtol, atol=atol, dense_output=True)
    else:
        s = solve_ivp(fun, (0, m.t_end), [m.init[c] for c in m.compartments], method=method, rtol=rtol, atol=atol, dense_output=True)
    return s


def _peak_from(s, idx, t_end):
    tt = np.linspace(0, t_end, M["peak_points"])
    tot = s.sol(tt)[idx].sum(axis=0)
    k = int(np.argmax(tot))
    lo, hi = tt[max(k - 1, 0)], tt[min(k + 1, len(tt) - 1)]
    res = minimize_scalar(lambda t: -float(s.sol(t)[idx].sum()), bounds=(lo, hi), method="bounded", options=dict(xatol=1e-10 * max(t_end, 1)))
    tp, vp = (float(res.x), float(-res.fun)) if -res.fun >= tot[k] else (float(tt[k]), float(tot[k]))
    return tp, vp, tot


def outbreak(m, r):
    """Peak of the infected and cumulative new infections over the simulated period. Only populations of individuals are measured: a bacterial
    or spore load (a compartment with no flows to other compartments) is never added to people, and when the infected live in more than one
    population (hosts and vectors) each is measured on its own. The first population keeps the keys 'peak' and 'attack'; the others are
    'peak_2', 'attack_2', ..."""
    groups = populations(m) or [list(m.compartments)]
    multi = len(groups) > 1
    sA = _run(m, ST.SIM["method"], ST.SIM["rtol"], ST.SIM["atol"], True, groups)
    sB = _run(m, "Radau", 1e-10, 1e-12, True, groups)
    if not (sA.success and sB.success):
        why = "the integration did not complete"
        return [_row("peak", "Epidemic peak", A.NODEC, f"Not decided: {why}.", [], []),
                _row("attack", "Total infections", A.NODEC, f"Not decided: {why}.", [], [])]
    nc = len(m.compartments)
    rows = []
    for k, comp in enumerate(groups):
        idx = [m.compartments.index(c) for c in comp if c in m.infected]       # only individuals: a bacterial or spore load is not added to people
        memb = [m.compartments.index(c) for c in comp]
        N0 = float(sum(m.init[c] for c in comp)); sfx = "" if k == 0 else f"_{k + 1}"
        who = ("among " + ", ".join(comp)) if multi else ""
        rows += _outbreak_rows(m, r, sA, sB, idx, memb, N0, nc + k, sfx, who, [m.compartments[i] for i in idx])
    return rows


def _outbreak_rows(m, r, sA, sB, idx, memb, N0, col, sfx, who, inf_names):
    rows = []
    # ---- peak
    tp, vp, tot = _peak_from(sA, idx, m.t_end)
    tpB, vpB, _ = _peak_from(sB, idx, m.t_end)
    i0, iend = float(tot[0]), float(tot[-1])
    interior = vp > i0 * (1 + M["interior_peak_tol"]) + 1e-12 and vp > iend * (1 + M["interior_peak_tol"]) + 1e-12
    rel = abs(vp - vpB) / max(abs(vp), 1e-300)
    chk = _chk("Peak agrees across two integrators", PASS if rel < M["peak_agree_tol"] else FAIL,
               f"LSODA {vp:.6g} vs Radau {vpB:.6g} (relative difference {rel:.1e})")
    Ntot = float(sum(sA.sol(tp)[memb]))
    of = f" {who}" if who else ""
    cond = ["One deterministic run from your initial conditions and baseline parameters; a different seed size or timing changes the peak.",
            f"Peak of the total infected ({', '.join(inf_names)}), searched over $0\\le t\\le {m.t_end:g}$."]
    if who:
        cond.append(f"Measured within this population only ({who[6:]}); the other population is reported separately.")
    pop_word = "of that population" if who else "of the population"
    if interior:
        text = (f"The infection{of} peaks at ${vp:.4g}$ (about ${100 * vp / Ntot:.3g}\\%$ {pop_word} at that time) at $t \\approx {tp:.4g}${U.at_time(m, tp)}.")
    elif iend >= i0:
        text = f"No epidemic peak{of} within the simulated period: the infected number rises (or levels off) to ${iend:.4g}$ by $t={m.t_end:g}${U.at_time(m, m.t_end)}, so the maximum is the final value."
    else:
        text = f"No epidemic peak{of}: the infected number only declines from its initial value ${i0:.4g}$."
    rows.append(_row("peak" + sfx, "Epidemic peak" + (f" ({who[6:]})" if who else ""), A.NODEC if chk["status"] == FAIL else A.NUM, text, cond, [chk], value=vp,
                     time=tp, interior=bool(interior), prevalence=vp / Ntot if Ntot else None, group=who[6:] or None))
    # ---- total infections
    cumA, cumB = float(sA.y[col, -1]), float(sB.y[col, -1])
    relc = abs(cumA - cumB) / max(abs(cumA), 1e-300)
    chk2 = _chk("Total infections agree across two integrators", PASS if relc < M["attack_agree_tol"] else FAIL,
                f"LSODA {cumA:.6g} vs Radau {cumB:.6g} (relative difference {relc:.1e})")
    peak_ref = max(vp, i0)
    finished = iend <= M["finished_fraction"] * peak_ref
    closed = bool(r["wp"]["closed"])
    cond2 = ["Counts every flow flagged as a new infection" + (" that ends in this population" if who else "") + ", integrated from $t=0$; re-infection counts again.",
             f"Reported per unit of the initial population ($N_0={N0:g}$)" + (" of this population." if who else ".")]
    if finished:
        nm = "Final epidemic size" if closed else "Total infections"
        text2 = (f"The outbreak{of} has run its course by $t={m.t_end:g}${U.at_time(m, m.t_end)}: ${cumA:.4g}$ new infections in total, i.e. ${cumA / N0:.4g}$ per unit of the initial population"
                 + (" (final size)." if closed else "."))
    else:
        nm = "Total infections (to end of simulation)"
        text2 = (f"The infection{of} is still active at $t={m.t_end:g}${U.at_time(m, m.t_end)}, so this is a running total, not a final size: ${cumA:.4g}$ new infections so far "
                 f"(${cumA / N0:.4g}$ per unit of the initial population). Lengthen the time span to see the end of the outbreak.")
    rows.append(_row("attack" + sfx, nm + (f" ({who[6:]})" if who else ""), A.NODEC if chk2["status"] == FAIL else A.NUM, text2, cond2, [chk2], value=cumA,
                     per_capita=cumA / N0, finished=bool(finished), closed=closed, group=who[6:] or None))
    return rows


# ------------------------------------------------------------------ 4. herd-immunity threshold
def _hit_unavailable(why):
    return _row("hit", "Herd-immunity threshold", A.NODEC, f"Not decided: {why}", [], [])


def herd_immunity(m, r):
    ng = r["ngm"]; R0 = r["R0num"]
    if ng.get("zero"):
        return _hit_unavailable("$R_0=0$ here (nonlinear incidence), so there is no invasion threshold to lower.")
    inf = [(f, e, eN) for f, e, eN in zip(m.flows, m.fluxes, m.fluxes_N) if f.infection]
    srcs = sorted({f.src for f, _, _ in inf if f.src is not None})
    if any(f.src is None for f, _, _ in inf) or len(srcs) != 1:
        return _hit_unavailable("infection arises from more than one source compartment (for example hosts and vectors, or re-infection of latent or "
                                "recovered individuals), or from outside; the threshold then depends on which group is immunised.")
    s = srcs[0]; xs = m.x[s]
    for f, _, eN in inf:
        if sp.simplify(sp.diff(eN, xs, 2)) != 0 or sp.simplify(sp.diff(eN, xs)) == 0:
            return _hit_unavailable(f"the incidence is not proportional to the susceptible compartment {s}, so $R$ does not scale linearly "
                                    "with the susceptible fraction.")
    qc = max(0.0, 1.0 - 1.0 / R0)
    lab = A.DERIVED if A.r0_exact(ng) else A.NUM
    cond = [f"Susceptible pool: {s}. Immunising a fraction $q$ of it moves those individuals into an immune state; they stay in the population "
            "(total population unchanged) and nothing else in the model changes.",
            "Immunity is perfect and in place before the outbreak. With a vaccine of efficacy $\\epsilon$, the coverage needed is $q_c/\\epsilon$.",
            "Because the infection terms are linear in the susceptible compartment, the reproduction number becomes $(1-q)R_0$, so invasion stops once $q \\ge 1-1/R_0$."]
    # independent check: recompute the reproduction number numerically with the susceptible pool reduced by q
    chks = []
    try:
        inf_syms = [m.x[c] for c in m.infected]
        FvN = sp.Matrix([sum((eN for f, _, eN in inf if f.dst == c), sp.Integer(0)) for c in m.infected]).jacobian(inf_syms)
        dd = {m.x[c]: v for c, v in zip(m.compartments, r["dfe_num"])}
        Ntot = float(sum(r["dfe_num"]))
        Vn = np.array(ng["V"].subs({**m.pvals, **{m.x[c]: m.init[c] for c in m.compartments}}).evalf(), dtype=float)
        def Rq(q):
            sub = {**m.pvals, **dd, m.N_sym: Ntot}; sub[xs] = (1 - q) * dd[xs]
            Fq = np.array(FvN.subs(sub).evalf(), dtype=float)
            return float(max(abs(np.linalg.eigvals(Fq @ np.linalg.inv(Vn)))))
        r0chk = Rq(0.0)
        if abs(r0chk - R0) > 1e-6 * max(1.0, R0):
            chks.append(_chk("Reproduction number with the susceptible pool reduced", FAIL,
                             f"the independent recomputation gives $R_0$={r0chk:.6g}, not {R0:.6g}; the threshold cannot be trusted"))
        elif R0 > 1:
            at, below, above = Rq(qc), Rq(qc * 0.9), Rq(min(1.0, qc * 1.1))
            ok = abs(at - 1) < M["hit_check_tol"] and below > 1 and above < 1
            chks.append(_chk("Reproduction number with the susceptible pool reduced", PASS if ok else FAIL,
                             f"$R$ at $q_c$ = {at:.8g} (should be 1); at 0.9 $q_c$ = {below:.4g} (>1); at 1.1 $q_c$ = {above:.4g} (<1)"))
        else:
            chks.append(_chk("Reproduction number with the susceptible pool reduced", PASS, f"$R_0$ = {r0chk:.6g} reproduced with q = 0"))
    except Exception as e:
        chks.append(_chk("Reproduction number with the susceptible pool reduced", SKIP, f"not run ({type(e).__name__})"))
    if any(c["status"] == FAIL for c in chks):
        lab = A.NODEC
    if R0 <= 1:
        text = f"$R_0 \\approx {R0:.4g} \\le 1$: no immunisation is needed to prevent invasion ($q_c=0$)."
    else:
        text = (f"At least a fraction $q_c = 1-1/R_0 \\approx {qc:.4g}$ of the susceptible pool ({s}) must be immune to stop the infection invading "
                f"(about ${100 * qc:.3g}\\%$).")
    return _row("hit", "Herd-immunity threshold", lab, text, cond, chks, value=qc, pool=s)


# ------------------------------------------------------------------ driver
def metrics(m, r):
    """All outcome measures; also records the cross-checks in the verification table so the summary count includes them."""
    rows = []
    for fn in (growth, herd_immunity):
        try: rows.append(fn(m, r))
        except Exception as e: rows.append(_row(fn.__name__, fn.__name__, A.NODEC, f"Not decided: {type(e).__name__}: {e}", [], []))
    try: rows[1:1] = outbreak(m, r)
    except Exception as e: rows[1:1] = [_row("peak", "Epidemic peak", A.NODEC, f"Not decided: {type(e).__name__}: {e}", [], [])]
    order = ["growth", "peak", "attack", "hit"]
    base = lambda k: re.sub(r"_\d+$", "", k)
    rows.sort(key=lambda x: (order.index(base(x["key"])) if base(x["key"]) in order else 99, x["key"]))
    v = r.get("verif")
    if v is not None:
        for x in rows:
            for c in x["checks"]:
                v["rows"].append(dict(key=f"metric_{x['key']}", name=f"{x['name']}: {c['name']}", status=c["status"], detail=c["detail"], n=0))
                if c["status"] == FAIL:
                    v["any_fail"] = True
    return dict(rows=rows, by_key={x["key"]: x for x in rows})
