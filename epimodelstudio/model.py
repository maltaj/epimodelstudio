"""Model specification: compartments, parameters and flows -> symbolic ODE system."""
from dataclasses import dataclass, field
import sympy as sp
from .safeparse import parse_rate, ExpressionError
from .validate import ModelError, pre_check, post_check, check_free_text
from . import units as U
from .symbols import tex as _tex_sym


@dataclass
class Flow:
    src: str | None          # None = inflow from outside (births, recruitment, immigration)
    dst: str | None          # None = outflow to outside (natural death, disease death, emigration)
    rate: str                # total flux per unit time, e.g. "beta*S*I/N" or "sigma*E"
    infection: bool = False  # True if this flux is a NEW infection (goes into the F matrix of the NGM)
    label: str | None = None


class Model:
    def __init__(self, name, compartments, parameters, flows, infected, init, t_end=100.0,
                 sweep=None, positions=None, time_unit="unspecified", pop_unit="unspecified", param_info=None, observations=None):
        self.name = name
        self.compartments = list(compartments)
        self.parameters = dict(parameters)
        self.flows = [f if isinstance(f, Flow) else Flow(**f) for f in flows]
        self.infected = list(infected)
        self.init = dict(init)
        self.t_end = t_end
        self.sweep = sweep
        self.positions = positions
        self.time_unit, self.pop_unit = time_unit, pop_unit
        self.param_info, self.observations = dict(param_info or {}), observations
        check_free_text(self.name, self.sweep, self.positions, self.parameters)
        pre_check(self.compartments, self.parameters, self.flows, self.infected, self.init, self.t_end)
        self._build()
        self._base_warnings = post_check(self)
        self.declare()

    def declare(self, time_unit=None, pop_unit=None, param_info=None, observations=None):
        """Set or change the declared units, parameter information (unit, label, bounds, source) and observations, and re-validate them.
        Raises ModelError for an invalid declaration or when every parameter has a unit and the units do not add up."""
        saved = (self.time_unit, self.pop_unit, self.param_info, self.observations)
        if time_unit is not None: self.time_unit = time_unit
        if pop_unit is not None: self.pop_unit = pop_unit
        if param_info is not None: self.param_info = dict(param_info)
        if observations is not None: self.observations = observations
        try:
            extra = U.check_declaration(self)
        except U.UnitError as e:
            self.time_unit, self.pop_unit, self.param_info, self.observations = saved      # a refused change leaves the model as it was
            raise ModelError(str(e)) from None
        self.warnings = list(self._base_warnings) + extra

    def to_dict(self):
        from .repro import model_to_dict
        return model_to_dict(self)

    def save(self, path):
        from .repro import save_model
        return save_model(self, path)

    @property
    def hash(self):
        from .repro import model_hash
        return model_hash(self)

    @classmethod
    def from_dict(cls, d):
        from .repro import model_from_dict
        return model_from_dict(d)

    def _build(self):
        self.t = sp.Symbol("t")
        self.x = {c: sp.Symbol(c, nonnegative=True) for c in self.compartments}
        self.p = {k: sp.Symbol(k, positive=True) for k in self.parameters}
        self.N = sum(self.x.values())
        self.NT = sp.Symbol("N_T", positive=True)          # conserved total population (closed models)
        loc = {**self.x, **self.p, "N": self.N}
        for f in self.flows:
            for end in (f.src, f.dst):
                if end is not None and end not in self.x:
                    raise ValueError(f"Unknown compartment '{end}' in flow {f}")
        self.fluxes = [parse_rate(f.rate, loc) for f in self.flows]
        # same rates with the total population N kept as a symbol (used for drawing: N must not make every compartment look coupled)
        self.N_sym = sp.Symbol("N", positive=True)
        self.fluxes_N = [parse_rate(f.rate, {**self.x, **self.p, "N": self.N_sym}) for f in self.flows]
        rhs = {c: sp.Integer(0) for c in self.compartments}
        for f, e in zip(self.flows, self.fluxes):
            if f.src is not None: rhs[f.src] -= e
            if f.dst is not None: rhs[f.dst] += e
        self.rhs = {c: sp.expand(v) for c, v in rhs.items()}
        # linear conservation laws of the flow structure (sums of compartments that never change). One law over every compartment
        # is the usual closed population N_T; several laws (e.g. hosts and vectors) each get their own constant total.
        Sig = sp.zeros(len(self.compartments), len(self.flows))
        for j, f in enumerate(self.flows):
            if f.src is not None: Sig[self.compartments.index(f.src), j] -= 1
            if f.dst is not None: Sig[self.compartments.index(f.dst), j] += 1
        self.laws, self.tot = [], [self.NT]
        for k, w in enumerate(Sig.T.nullspace() if len(self.flows) else []):
            w = w * sp.ilcm(*[sp.fraction(sp.nsimplify(e))[1] for e in w])
            if any(e < 0 for e in w):                     # keep only laws that are plain (non-negative) sums
                continue
            wd = {c: w[i] for i, c in enumerate(self.compartments) if w[i] != 0}
            total = len(wd) == len(self.compartments) and len(set(wd.values())) == 1
            sym = self.NT if total else sp.Symbol(f"N_T{k + 1}", positive=True)
            self.laws.append((sym, wd))
            if not total: self.tot.append(sym)
        undefined = set().union(*[v.free_symbols for v in self.rhs.values()]) - set(self.x.values()) - set(self.p.values())
        if undefined:
            raise ValueError(f"Undefined symbols in rates: {undefined}")
        for c in self.infected:
            if c not in self.x: raise ValueError(f"infected compartment '{c}' not in compartments")

    @property
    def pvals(self):
        d = {self.p[k]: v for k, v in self.parameters.items()}
        d[self.NT] = float(sum(self.init.values()))
        for sym, wd in self.laws:
            d[sym] = float(sum(w * self.init[c] for c, w in wd.items()))
        return d

    def display_rhs(self, c):
        """The right-hand side of d(c)/dt written with like terms collected, for printing only (the analysis uses self.rhs).
        Terms with the same state factor are added up and their parameter part is factored, e.g. B p r2 - B r2 -> B r2 (p - 1).
        If the collected form cannot be shown to equal the original exactly, the original is returned."""
        cache = self.__dict__.setdefault("_display_rhs", {})
        if c not in cache:
            cache[c] = self._collect_terms(self.rhs[c])
        return cache[c]

    def _collect_terms(self, e):
        try:
            pars = list(self.p.values())
            groups, order = {}, []
            for t in sp.Add.make_args(e):
                state, par = t.as_independent(*pars, as_Add=False)
                if state.could_extract_minus_sign():
                    state, par = -state, -par
                if state not in groups:
                    groups[state] = []; order.append(state)
                groups[state].append(par)
            def tidy(terms):
                poly, fr = [], {}
                for t in terms:
                    num, den = sp.fraction(sp.together(t))
                    if den.free_symbols & set(pars):
                        fr.setdefault(den, []).append(num)
                    else:
                        poly.append(t)
                parts = [sp.factor(sp.Add(*poly))] if poly else []
                parts += [sp.factor(sp.Add(*nums)) / den for den, nums in fr.items()]
                return sp.Add(*[x for x in parts if x != 0], evaluate=False)
            new = sp.Add(*[state * tidy(groups[state]) for state in order], evaluate=False)
            if sp.cancel(sp.together(new - e)) == 0:
                return new
        except Exception:
            pass
        return e

    def latex_ode(self):
        out = []
        for c in self.compartments:
            out.append(rf"\frac{{d{c}}}{{dt}} = " + _tex_sym(self.display_rhs(c)))
        return out
