"""Model validation. The engine either refuses a malformed model with a message that says what to fix, or runs it and attaches
warnings to the report. It never silently analyses something it cannot interpret.

ERRORS (ModelError, raised when the model is created) are problems that make the analysis meaningless or impossible.
WARNINGS (kept in model.warnings, printed in the report) are suspicious but legitimate structures, usually typos.
"""
import keyword, math, re
import numpy as np
import sympy as sp
from .safeparse import parse_rate, ExpressionError


class ModelError(ValueError):
    """The model definition is not valid; the message says which part and why."""


RESERVED = {"N"}                     # N = total population in rate expressions
_ident = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")


def _err(msg): raise ModelError(msg)


def check_free_text(name, sweep=None, positions=None, params=None):
    """The model's name and layout are shown on pages and drawn on the diagram, so their shape is checked like everything else."""
    if not isinstance(name, str) or not (1 <= len(name) <= 200) or any(ord(ch) < 32 for ch in name):
        _err("The model name must be text of 1 to 200 characters, without control characters.")
    if sweep is not None and not (isinstance(sweep, str) and _ident.match(sweep)):
        _err("'sweep' must be the name of one parameter (the one to vary in the parameter-sweep figure).")
    if sweep is not None and params is not None and sweep not in params:
        _err(f"'sweep' names '{sweep}', which is not a parameter of this model. Parameters: {sorted(params)}.")
    if positions is not None:
        ok = isinstance(positions, dict) and all(isinstance(k, str) and isinstance(v, (list, tuple)) and len(v) == 2
                                                 and all(isinstance(z, (int, float)) and not isinstance(z, bool) and math.isfinite(z) for z in v)
                                                 for k, v in positions.items())
        if not ok: _err("'positions' must map a compartment name to [x, y] numbers.")


def pre_check(comps, params, flows, infected, init, t_end):
    """Checks that must pass before any symbolic work."""
    if not comps: _err("The model has no compartments.")
    if len(set(comps)) != len(comps):
        dup = sorted({c for c in comps if comps.count(c) > 1}); _err(f"Duplicate compartment names: {dup}.")
    for c in comps:
        if not isinstance(c, str) or not _ident.match(c) or keyword.iskeyword(c):
            _err(f"Compartment name '{c}' is not a valid name: use letters, digits and underscores, starting with a letter.")
        if c in RESERVED or re.match(r"^N_T\d*$", c):
            _err(f"Compartment name '{c}' is reserved ('N' means the total population in rate expressions).")
    for k, v in params.items():
        if not isinstance(k, str) or not _ident.match(k): _err(f"Parameter name '{k}' is not a valid name.")
        if k in comps: _err(f"'{k}' is used both as a compartment and as a parameter.")
        if k in RESERVED or re.match(r"^N_T\d*$", k): _err(f"Parameter name '{k}' is reserved.")
        try: fv = float(v)
        except (TypeError, ValueError): _err(f"Parameter '{k}' must be a number, got {v!r}.")
        if not math.isfinite(fv): _err(f"Parameter '{k}' must be finite, got {v}.")
        if fv < 0: _err(f"Parameter '{k}' = {v} is negative; rates and probabilities must be non-negative "
                        "(write a loss as a separate outflow instead of a negative rate).")
    if not flows: _err("The model has no flows.")
    for i, f in enumerate(flows, 1):
        tag = f"Flow {i} ({f.src} -> {f.dst}, rate '{f.rate}')"
        if f.src is None and f.dst is None: _err(f"{tag}: both ends are outside the system; a flow needs a source or a target compartment.")
        if f.src is not None and f.src == f.dst: _err(f"{tag}: source and target are the same compartment; this flow does nothing.")
        for end in (f.src, f.dst):
            if end is not None and end not in comps:
                _err(f"{tag}: unknown compartment '{end}'. Known compartments: {comps}.")
        if not isinstance(f.rate, str) or not f.rate.strip(): _err(f"{tag}: the rate expression is empty.")
        try:
            parse_rate(f.rate, {n: sp.Symbol(n) for n in list(comps) + list(params) + ["N"]})
        except ExpressionError as e:
            _err(f"{tag}: {e}")
        except Exception as e:
            _err(f"{tag}: the rate expression cannot be read ({type(e).__name__}: {e}). Use * for products, ** for powers, "
                 "e.g. 'beta*S*I/N'.")
    if not infected: _err("No infected compartments given: R0 and the stability analysis need to know which compartments carry the disease.")
    for c in infected:
        if c not in comps: _err(f"Infected compartment '{c}' is not one of the compartments {comps}.")
    if len(set(infected)) != len(infected): _err("The list of infected compartments contains duplicates.")
    missing = [c for c in comps if c not in init]
    if missing: _err(f"Initial values are missing for {missing}.")
    extra = [c for c in init if c not in comps]
    if extra: _err(f"Initial values were given for unknown compartments {extra}.")
    for c, v in init.items():
        try: fv = float(v)
        except (TypeError, ValueError): _err(f"Initial value of {c} must be a number, got {v!r}.")
        if not math.isfinite(fv) or fv < 0: _err(f"Initial value of {c} = {v} must be a finite non-negative number.")
    if sum(float(v) for v in init.values()) == 0: _err("All initial values are zero: nothing to simulate.")
    try:
        if not (float(t_end) > 0 and math.isfinite(float(t_end))): raise ValueError
    except (TypeError, ValueError): _err(f"t_end must be a positive number, got {t_end!r}.")


def post_check(m):
    """Symbolic checks on the built model. Raises ModelError for hard problems, returns a list of warnings."""
    warns = []
    zero_at = {}
    # (1) positivity: on the face x_c = 0 the net vector field must not point outward. A rate that is undefined there is an error.
    xs_ = [m.x[c] for c in m.compartments]
    rng0 = np.random.default_rng(1)
    for c in m.compartments:
        v = sp.simplify(m.rhs[c].subs(m.x[c], 0))
        if v.has(sp.zoo, sp.nan, sp.oo):
            _err(f"A rate is undefined when {c} = 0 (division by zero), so the model is not defined on the boundary of the state space.")
        if v == 0: continue
        try:
            fn = sp.lambdify([x for x in xs_ if x != m.x[c]] + list(m.p.values()), v, "numpy")
            others = len(xs_) - 1
            with np.errstate(all="ignore"):
                vals = [float(fn(*rng0.uniform(0, 2, others), *[m.parameters[k] for k in m.p])) for _ in range(200)]
        except Exception:
            continue
        neg = sum(1 for z in vals if z < -1e-12)
        culprits = [f"Flow {i} ({f.src} -> {f.dst}, rate '{f.rate}')" for i, (f, e) in enumerate(zip(m.flows, m.fluxes), 1)
                    if f.src == c and sp.simplify(e.subs(m.x[c], 0)) != 0]
        if neg == len(vals):
            _err(f"{c} can be driven negative: when {c} = 0 its net rate of change is always negative"
                 + (f" (check {', '.join(culprits)}: a flow out of {c} must be proportional to {c}, e.g. 'gamma*{c}')." if culprits else "."))
        if neg:
            warns.append(f"Positivity of {c} is not guaranteed everywhere: at {c} = 0 its net rate of change is negative for some states "
                         f"({neg} of {len(vals)} random samples). Typical for density-dependent losses; the solution stays non-negative only "
                         "in part of the state space.")
    # (2) negative flux at the baseline parameters for positive states
    xs = [m.x[c] for c in m.compartments]
    rng = np.random.default_rng(0)
    pv = {m.p[k]: v for k, v in m.parameters.items()}
    for i, (f, e) in enumerate(zip(m.flows, m.fluxes), 1):
        try:
            fn = sp.lambdify(xs + list(m.p.values()), e, "numpy")
            with np.errstate(all="ignore"):
                vals = [float(fn(*rng.uniform(0.05, 1.0, len(xs)), *[m.parameters[k] for k in m.p])) for _ in range(30)]
        except Exception:
            continue
        if min(vals) < -1e-12:
            _err(f"Flow {i} ({f.src} -> {f.dst}, rate '{f.rate}'): the rate is negative for some positive states at your parameter values. "
                 "Fluxes must be non-negative; rewrite the term or split it into separate in- and outflows.")
        if all(abs(v) < 1e-14 for v in vals):
            warns.append(f"Flow {i} ({f.src} -> {f.dst}, rate '{f.rate}') is zero at your parameter values, so it has no effect. "
                         "Is a parameter set to 0 by mistake?")
    # (3) structure
    inflow = {c: [] for c in m.compartments}; outflow = {c: [] for c in m.compartments}
    for f in m.flows:
        if f.dst: inflow[f.dst].append(f)
        if f.src: outflow[f.src].append(f)
    syms_used = set().union(*[e.free_symbols for e in m.fluxes])
    for c in m.compartments:
        touched = inflow[c] or outflow[c] or any(m.x[c] in e.free_symbols for e in m.fluxes_N)
        if not touched:
            warns.append(f"Compartment '{c}' is not connected to anything: no flow enters or leaves it and no rate uses it.")
        elif not inflow[c] and not outflow[c]:
            warns.append(f"Compartment '{c}' only appears inside rate expressions; no flow enters or leaves it, so it stays constant.")
        elif not inflow[c] and c not in m.infected and not any(f.infection and f.src == c for f in m.flows):
            warns.append(f"Compartment '{c}' has no inflow: it can only be depleted (it will empty out, or stays at its initial value).")
        if c in m.infected and not outflow[c]:
            warns.append(f"Infected compartment '{c}' has no outflow: individuals never recover or die, so the infection cannot end. "
                         "Is a recovery or death flow missing?")
    unused = [k for k in m.parameters if m.p[k] not in syms_used]
    if unused: warns.append(f"Parameters never used in any rate: {unused}. Check for a typo in a rate expression.")
    bad_inf = [i for i, f in enumerate(m.flows, 1) if f.infection and (f.dst is None or f.dst not in m.infected)]
    for i in bad_inf:
        warns.append(f"Flow {i} is marked as a new infection but does not enter an infected compartment, so R0 ignores it.")
    if not any(f.infection for f in m.flows):
        _err("No flow is marked as a new infection (infection=True), so R0 cannot be derived. Mark the transmission flow(s).")
    if all(m.init[c] == 0 for c in m.infected):
        warns.append("All infected compartments start at 0: the simulation will show no outbreak (seed some infection).")
    # (4) population balance: births without deaths (or the reverse) means no equilibrium
    dN = sp.simplify(sum(m.rhs.values()))
    if dN != 0:
        births = [f for f in m.flows if f.src is None]; losses = [f for f in m.flows if f.dst is None]
        if births and not losses:
            warns.append("The model has recruitment but nothing leaves the system: the population grows without bound, so there is no "
                         "disease-free equilibrium with finite size.")
        elif losses and not births and all(not f.src is None for f in losses):
            warns.append("The model has losses (death/emigration) but no recruitment: the population dies out, so any equilibrium is the "
                         "empty state.")
    return warns


def check(m):
    return post_check(m)
