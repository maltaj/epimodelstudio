"""Units, durations and observations for the model file (schema epimodel-model/2).

The model has a TIME unit (hour, day, week, month, year or 'unspecified') and a POPULATION unit (people, individuals, animals,
proportion or 'unspecified'). A parameter may declare a unit (e.g. '1/day'), may be entered as a duration ('infectious period = 5 days'),
and may carry a label, bounds and a source. The engine always works with the rate in the model's own time unit; the entered form is kept
so the file shows what the researcher wrote.

Unit strings use a strict, safely parsed grammar (no eval): numbers 1, the names dimensionless, time, pop, hour/day/week/month/year,
person/individual/animal (and plurals), the operators * and /, powers (** or ^ with an integer), and brackets. Examples: 1/day, 1/(person*day),
person/day, day, dimensionless, 1/time.
"""
import ast
import difflib
import math
from fractions import Fraction

import sympy as sp

TIME_UNITS = {"hour": 1 / 24, "day": 1.0, "week": 7.0, "month": 365.25 / 12, "year": 365.25}       # length of each unit in days
POP_UNITS = ("people", "individuals", "animals", "proportion")
POP_TOKENS = {"person", "people", "individual", "individuals", "animal", "animals", "pop"}
_POP_NAME = {"people": "person", "individuals": "individual", "animals": "animal"}
PARAM_KEYS = {"value", "unit", "duration", "duration_unit", "label", "min", "max", "source"}
OBS_KEYS = {"name", "quantity", "unit", "time_unit", "reporting_fraction", "note"}
OBS_SPECIAL = ("new_infections", "cumulative_new_infections")
MAX_UNIT_LENGTH = 100


class UnitError(ValueError):
    """A units, duration or observation declaration is not valid; the message says what to fix."""


# ---------------------------------------------------------------------------------------------------- unit strings
def check_unit_names(time_unit, pop_unit):
    if time_unit != "unspecified" and time_unit not in TIME_UNITS:
        raise UnitError(f"Unknown time unit {time_unit!r}. Use one of: {', '.join(TIME_UNITS)}, or leave it out for 'unspecified'.")
    if pop_unit != "unspecified" and pop_unit not in POP_UNITS:
        raise UnitError(f"Unknown population unit {pop_unit!r}. Use one of: {', '.join(POP_UNITS)}, or leave it out for 'unspecified'.")


def parse_unit(text, time_unit):
    """Parse a unit string. Returns (T, P, scale): the exponents of time and population, and the factor that converts a value in this unit
    into the model's own time unit (for example '1/year' with a model in days gives scale 1/365.25)."""
    if not isinstance(text, str) or not text.strip():
        raise UnitError("A unit must be text such as '1/day'.")
    if len(text) > MAX_UNIT_LENGTH:
        raise UnitError(f"The unit {text[:20]!r}... is too long.")
    try:
        tree = ast.parse(text.strip().replace("^", "**"), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise UnitError(f"The unit {text!r} cannot be read. Examples: 1/day, 1/(person*day), person/day, dimensionless.") from None
    known = ["dimensionless", "time", *TIME_UNITS, *POP_TOKENS]

    def walk(n):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and n.value == 1 and not isinstance(n.value, bool) and isinstance(n.value, int):
            return Fraction(0), Fraction(0), 1.0
        if isinstance(n, ast.Name):
            nm = n.id
            if nm == "dimensionless":
                return Fraction(0), Fraction(0), 1.0
            if nm == "time":
                return Fraction(1), Fraction(0), 1.0
            if nm in TIME_UNITS:
                if time_unit == "unspecified":
                    raise UnitError(f"The unit uses '{nm}' but the model's time unit is not declared. Declare it (\"time_unit\": \"{nm}\") "
                                    "or write the unit with the generic word 'time' (for example 1/time).")
                return Fraction(1), Fraction(0), TIME_UNITS[nm] / TIME_UNITS[time_unit]
            if nm in POP_TOKENS:
                return Fraction(0), Fraction(1), 1.0
            close = difflib.get_close_matches(nm, known, n=1)
            raise UnitError(f"Unknown unit name '{nm}'." + (f" Did you mean '{close[0]}'?" if close else f" Known names: {', '.join(known)}."))
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mult, ast.Div)):
            a, b = walk(n.left), walk(n.right)
            if isinstance(n.op, ast.Mult):
                return a[0] + b[0], a[1] + b[1], a[2] * b[2]
            return a[0] - b[0], a[1] - b[1], a[2] / b[2]
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            e = n.right
            sign = 1
            if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
                sign, e = -1, e.operand
            if not (isinstance(e, ast.Constant) and isinstance(e.value, int) and not isinstance(e.value, bool) and 0 <= e.value <= 6):
                raise UnitError("Powers in a unit must be small whole numbers, for example day^2.")
            k = sign * e.value
            a = walk(n.left)
            return a[0] * k, a[1] * k, a[2] ** k
        raise UnitError(f"The unit {text!r} uses syntax that is not allowed. Use names, * / ^ and brackets.")
    return walk(tree)


def unit_string(T, P, time_unit="unspecified", pop_unit="unspecified"):
    """Canonical text for a dimension (in the model's own units), e.g. (-1, 0) -> '1/day'."""
    tname = time_unit if time_unit in TIME_UNITS else "time"
    pname = _POP_NAME.get(pop_unit, "pop")
    num, den = [], []
    for name, e in ((pname, Fraction(P)), (tname, Fraction(T))):
        if e == 0:
            continue
        mag = abs(e)
        tok = name if mag == 1 else f"{name}^{mag}"
        (num if e > 0 else den).append(tok)
    if not num and not den:
        return "dimensionless"
    top = "*".join(num) if num else "1"
    if not den:
        return top
    return f"{top}/{den[0]}" if len(den) == 1 else f"{top}/({'*'.join(den)})"


def time_words(m):
    """('day', 'days') for a declared time unit, ('time unit', 'time units') otherwise; used in sentences."""
    tu = getattr(m, "time_unit", "unspecified")
    return (tu, tu + "s") if tu in TIME_UNITS else ("time unit", "time units")


def time_label(m):
    tu = getattr(m, "time_unit", "unspecified")
    return f"time ({tu}s)" if tu in TIME_UNITS else "time"


def population_label(m):
    pu = getattr(m, "pop_unit", "unspecified")
    return {"proportion": "proportion of the population", "people": "number of people", "individuals": "number of individuals",
            "animals": "number of animals"}.get(pu, "population")


# ---------------------------------------------------------------------------------------------------- one parameter entry
def _number(x, what, positive=False):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise UnitError(f"{what} must be a number, got {x!r}.")
    x = float(x)
    if not math.isfinite(x):
        raise UnitError(f"{what} must be finite, got {x}.")
    if positive and x <= 0:
        raise UnitError(f"{what} must be greater than 0, got {x}.")
    return x


def _text(x, what, limit):
    if not isinstance(x, str) or not x.strip():
        raise UnitError(f"{what} must be non-empty text.")
    if len(x) > limit:
        raise UnitError(f"{what} is too long (limit {limit} characters).")
    return x.strip()


def resolve_parameter(entry, time_unit, pop_unit):
    """Turn one entry of the file's 'parameters' into (engine_value, info). A bare number gives info None. info holds the unit (in the
    model's own units), label, bounds (engine units), source and the cleaned entered form."""
    if isinstance(entry, bool):
        raise UnitError(f"must be a number or an object, got {entry!r}.")
    if isinstance(entry, (int, float)):
        return _number(entry, "the value"), None
    if not isinstance(entry, dict):
        raise UnitError(f"must be a number or an object such as {{\"value\": 0.5, \"unit\": \"1/day\"}}, got {entry!r}.")
    extra = sorted(set(entry) - PARAM_KEYS)
    if extra:
        close = difflib.get_close_matches(extra[0], sorted(PARAM_KEYS), n=1)
        raise UnitError(f"unknown field {extra[0]!r}" + (f" (did you mean {close[0]!r}?)" if close else "") + f". Allowed fields: {', '.join(sorted(PARAM_KEYS))}.")
    has_v, has_d = "value" in entry, "duration" in entry
    if has_v == has_d:
        raise UnitError("give exactly one of 'value' (a rate or amount) or 'duration' (a length of time such as an infectious period).")
    info = {}
    if has_v:
        if "duration_unit" in entry:
            raise UnitError("'duration_unit' only goes with 'duration'.")
        v = _number(entry["value"], "'value'")
        if "unit" in entry:
            T, P, scale = parse_unit(entry["unit"], time_unit)
            engine, lo_f, hi_f = v * scale, scale, scale
            info["unit"] = unit_string(T, P, time_unit, pop_unit)
        else:
            engine, lo_f, hi_f = v, 1.0, 1.0
            info["unit"] = None
        lo = _number(entry["min"], "'min'") * lo_f if "min" in entry else None
        hi = _number(entry["max"], "'max'") * hi_f if "max" in entry else None
    else:
        if "unit" in entry:
            raise UnitError("a duration has no 'unit' field; use 'duration_unit' (for example \"day\") for its time unit.")
        d = _number(entry["duration"], "'duration'", positive=True)
        du = entry.get("duration_unit", time_unit if time_unit != "unspecified" else "time")
        if du == "time":
            factor = 1.0
        elif du in TIME_UNITS:
            if time_unit == "unspecified":
                raise UnitError(f"the duration is in {du}s but the model's time unit is not declared. Declare it (\"time_unit\") first.")
            factor = TIME_UNITS[du] / TIME_UNITS[time_unit]
        else:
            raise UnitError(f"unknown duration unit {du!r}. Use one of: {', '.join(TIME_UNITS)}.")
        engine = 1.0 / (d * factor)
        info["unit"] = unit_string(-1, 0, time_unit, pop_unit)
        dmin = _number(entry["min"], "'min'", positive=True) if "min" in entry else None
        dmax = _number(entry["max"], "'max'", positive=True) if "max" in entry else None
        lo = 1.0 / (dmax * factor) if dmax is not None else None        # a longer duration is a smaller rate
        hi = 1.0 / (dmin * factor) if dmin is not None else None
    if lo is not None and hi is not None and lo > hi:
        raise UnitError("'min' is larger than 'max'.")
    info["min"], info["max"] = lo, hi
    info["label"] = _text(entry["label"], "'label'", 120) if "label" in entry else None
    info["source"] = _text(entry["source"], "'source'", 500) if "source" in entry else None
    info["entered"] = {k: (v if isinstance(v, str) else float(v)) for k, v in entry.items()}
    return engine, info


# ---------------------------------------------------------------------------------------------------- the declaration of a whole model
def _clean_info(m):
    """Validate m.param_info (engine form) and attach each unit's dimension."""
    out = {}
    for k, info in (m.param_info or {}).items():
        if k not in m.parameters:
            raise UnitError(f"Information was given for '{k}', which is not a parameter.")
        info = dict(info)
        u = info.get("unit")
        if u is None:
            info["dim"] = None
        else:
            T, P, scale = parse_unit(u, m.time_unit)
            if abs(scale - 1.0) > 1e-9:
                raise UnitError(f"Parameter '{k}': the unit {u!r} is not in the model's own time unit ({m.time_unit}). Give the value in the model's "
                                "unit, or enter it in the file as {\"value\": ..., \"unit\": ...}, which converts it.")
            info["unit"] = unit_string(T, P, m.time_unit, m.pop_unit)
            info["dim"] = (T, P)
        for key in ("min", "max"):
            if info.get(key) is not None:
                info[key] = _number(info[key], f"Parameter '{k}': '{key}'")
        if info.get("min") is not None and info.get("max") is not None and info["min"] > info["max"]:
            raise UnitError(f"Parameter '{k}': 'min' is larger than 'max'.")
        for key, lim in (("label", 120), ("source", 500)):
            if info.get(key) is not None:
                info[key] = _text(info[key], f"Parameter '{k}': '{key}'", lim)
        out[k] = info
    return out


def clean_observations(obs, m):
    if obs in (None, []):
        return [], []
    if not isinstance(obs, list):
        raise UnitError("'observations' must be a list of entries such as {\"name\": \"weekly cases\", \"quantity\": \"new_infections\"}.")
    out, warns, names = [], [], set()
    for i, o in enumerate(obs, 1):
        if not isinstance(o, dict):
            raise UnitError(f"Observation {i} must be an object.")
        extra = sorted(set(o) - OBS_KEYS)
        if extra:
            raise UnitError(f"Observation {i}: unknown field {extra[0]!r}. Allowed fields: {', '.join(sorted(OBS_KEYS))}.")
        name = _text(o.get("name"), f"Observation {i}: 'name'", 80)
        if name in names:
            raise UnitError(f"Observation name {name!r} is used twice.")
        names.add(name)
        q = o.get("quantity")
        if q not in OBS_SPECIAL and q not in m.compartments:
            raise UnitError(f"Observation {name!r}: 'quantity' must be a compartment ({', '.join(m.compartments)}) or one of "
                            f"{', '.join(OBS_SPECIAL)}, got {q!r}.")
        rho = o.get("reporting_fraction", 1.0)
        rho = _number(rho, f"Observation {name!r}: 'reporting_fraction'")
        if not 0 < rho <= 1:
            raise UnitError(f"Observation {name!r}: 'reporting_fraction' must be greater than 0 and at most 1, got {rho}.")
        tu = o.get("time_unit", m.time_unit)
        if tu != "unspecified" and tu not in TIME_UNITS:
            raise UnitError(f"Observation {name!r}: unknown time unit {tu!r}.")
        if tu in TIME_UNITS and m.time_unit in TIME_UNITS and tu != m.time_unit:
            warns.append(f"Observation {name!r} is recorded per {tu} but the model runs in {m.time_unit}s; any comparison with data will "
                         "have to convert between them.")
        entry = dict(name=name, quantity=q, reporting_fraction=rho, time_unit=tu)
        if o.get("unit") is not None:
            entry["unit"] = _text(o["unit"], f"Observation {name!r}: 'unit'", 80)
        if o.get("note") is not None:
            entry["note"] = _text(o["note"], f"Observation {name!r}: 'note'", 300)
        out.append(entry)
    return out, warns


# ---------------------------------------------------------------------------------------------------- unit consistency of the flows
def _fmt(d, m):
    return unit_string(d[0], d[1], m.time_unit, m.pop_unit)


def flow_dimension_issues(m, info):
    """Walk each flow's rate expression and report places where the units cannot be right. Returns (issues, skipped_flows)."""
    track_p = m.pop_unit != "unspecified"
    pc = Fraction(0) if m.pop_unit == "proportion" else Fraction(1)
    zero = (Fraction(0), Fraction(0))
    sd = {m.x[c]: (Fraction(0), pc if track_p else Fraction(0)) for c in m.compartments}
    for k, sym in m.p.items():
        inf = info.get(k)
        sd[sym] = None if not inf or inf.get("dim") is None else (Fraction(inf["dim"][0]), Fraction(inf["dim"][1]) if track_p else Fraction(0))
    expected = (Fraction(-1), pc if track_p else Fraction(0))
    issues, skipped = [], []

    def dim(e, bad):
        if e.is_Number or e.is_NumberSymbol:
            return zero
        if e.is_Symbol:
            return sd.get(e)
        if e.is_Add or e.func in (sp.Min, sp.Max):
            ds = [dim(a, bad) for a in e.args]
            known = [d for d in ds if d is not None]
            for d in known[1:]:
                if d != known[0]:
                    bad.append(f"it adds or compares quantities with different units ({_fmt(known[0], m)} and {_fmt(d, m)}) inside '{e}'")
                    break
            return known[0] if known else None
        if e.is_Mul:
            ds = [dim(a, bad) for a in e.args]
            if any(d is None for d in ds):
                return None
            return (sum(d[0] for d in ds), sum(d[1] for d in ds))
        if e.is_Pow:
            b, ex = e.as_base_exp()
            db = dim(b, bad)
            if ex.is_Number:
                f = Fraction(str(sp.Rational(ex))) if ex.is_Rational else Fraction(float(ex)).limit_denominator(1000)
                return None if db is None else (db[0] * f, db[1] * f)
            dex = dim(ex, bad)
            if dex is not None and dex != zero:
                bad.append(f"an exponent in '{e}' has units ({_fmt(dex, m)}); exponents must be dimensionless")
            return zero if db == zero else None
        if e.func in (sp.exp, sp.log, sp.sin, sp.cos, sp.tan, sp.tanh):
            d = dim(e.args[0], bad)
            if d is not None and d != zero:
                bad.append(f"the argument of {e.func.__name__}(...) has units ({_fmt(d, m)}); it must be dimensionless")
            return zero
        if e.func == sp.Abs:
            return dim(e.args[0], bad)
        return None

    for i, (f, e) in enumerate(zip(m.flows, m.fluxes), 1):
        bad = []
        d = dim(e, bad)
        where = f"Flow {i} ({f.src or 'outside'} -> {f.dst or 'outside'}, rate '{f.rate}')"
        for b in bad:
            issues.append(f"{where}: {b}.")
        if d is None:
            skipped.append(i)
        elif not bad and d != expected:
            issues.append(f"{where}: the rate has units {_fmt(d, m)} but a flow must be {_fmt(expected, m)}"
                          + (" (individuals per unit time)" if track_p and pc == 1 else " (proportion per unit time)" if track_p else " (per unit time)")
                          + ". Check the units of the parameters in this rate" +
                          (", or whether it should be divided by N (frequency-dependent transmission)." if track_p and pc == 1 else "."))
    return issues, skipped


def check_declaration(m):
    """Validate everything the file declares about units, bounds and observations. Raises UnitError for an invalid declaration or for a
    unit mismatch when every parameter has a unit; otherwise returns warnings."""
    check_unit_names(m.time_unit, m.pop_unit)
    m.param_info = _clean_info(m)
    m.observations, warns = clean_observations(m.observations, m)
    for k, info in m.param_info.items():
        v = m.parameters[k]
        lo, hi = info.get("min"), info.get("max")
        if (lo is not None and v < lo * (1 - 1e-12)) or (hi is not None and v > hi * (1 + 1e-12)):
            rng = f"[{'-inf' if lo is None else format(lo, 'g')}, {'+inf' if hi is None else format(hi, 'g')}]"
            warns.append(f"Parameter '{k}' = {v:g} is outside its stated range {rng}.")
    declared = {k for k, i in m.param_info.items() if i.get("unit")}
    if not declared:
        return warns
    missing = [k for k in m.parameters if k not in declared]
    issues, skipped = flow_dimension_issues(m, m.param_info)
    if issues and not missing:
        raise UnitError("The units do not add up:\n- " + "\n- ".join(issues))
    warns.extend(issues)
    if missing:
        warns.append(f"Units are not declared for {missing}; the unit check could not cover the flows that use them.")
    return warns


# ---------------------------------------------------------------------------------------------------- changing the time unit
def rescale_time_unit(m, new_unit):
    """A copy of model m written in another time unit, describing the same dynamics (for example rates per day become rates per week).

    Every rate and duration is converted by its own time exponent (1/day -> 7/week, a duration of 14 days -> 2 weeks), the bounds and the
    horizon t_end are converted the same way, and states, initial values and the population unit are unchanged. The conversion is refused
    unless it is certain: the model needs a declared time unit, every parameter needs a declared unit, and the unit check of every flow must
    be complete (a flow whose units cannot be followed might hold a constant that has a time unit, which a rescale would leave wrong).
    Dimensionless results such as R0 are unchanged by the conversion."""
    from .repro import model_to_dict, model_from_dict
    old = m.time_unit
    if old not in TIME_UNITS:
        raise UnitError("The model's time unit is not declared, so it cannot be converted. Declare it first (for example \"time_unit\": \"day\").")
    if new_unit not in TIME_UNITS:
        raise UnitError(f"Unknown time unit {new_unit!r}. Use one of: {', '.join(TIME_UNITS)}.")
    if new_unit == old:
        return model_from_dict(model_to_dict(m))
    info = m.param_info or {}
    missing = [k for k in m.parameters if not (info.get(k) or {}).get("unit")]
    if missing:
        raise UnitError(f"Cannot convert to {new_unit}: no unit is declared for {missing}. Declare each parameter's unit (for example 1/{old}) "
                        "so every value can be converted.")
    issues, skipped = flow_dimension_issues(m, info)
    if issues or skipped:
        why = issues + ([f"the units of flow(s) {skipped} cannot be followed"] if skipped else [])
        raise UnitError(f"Cannot convert to {new_unit}: the units of the flows are not fully checked ({'; '.join(why)}).")
    ratio = TIME_UNITS[new_unit] / TIME_UNITS[old]            # one new unit is `ratio` old units
    d = model_to_dict(m)
    params = {}
    for k, v in m.parameters.items():
        T, P, _ = parse_unit(info[k]["unit"], old)
        factor = ratio ** (-float(T))                          # a rate (T = -1) is multiplied by the ratio, a duration (T = 1) divided
        entry = {"value": float(v) * factor, "unit": unit_string(T, P, new_unit, m.pop_unit)}
        for key in ("min", "max"):
            if info[k].get(key) is not None:
                entry[key] = float(info[k][key]) * factor
        for key in ("label", "source"):
            if info[k].get(key) is not None:
                entry[key] = info[k][key]
        params[k] = entry
    d["parameters"] = params
    d["time_unit"] = new_unit
    d["t_end"] = float(m.t_end) / ratio
    return model_from_dict(d)


# ---------------------------------------------------------------------------------------------------- display helpers
def per_time(m):
    tu = getattr(m, "time_unit", "unspecified")
    return f"per {tu}" if tu in TIME_UNITS else "per unit time"


def at_time(m, t):
    """'t = 16.5 days' style text pieces: returns the unit word to append after a time value ('' when the unit is unspecified)."""
    tu = getattr(m, "time_unit", "unspecified")
    return f" {tu}s" if tu in TIME_UNITS else ""


def has_unit_info(m):
    return bool(getattr(m, "param_info", None)) or getattr(m, "time_unit", "unspecified") != "unspecified" or \
        getattr(m, "pop_unit", "unspecified") != "unspecified"


def param_rows(m):
    """One dict per parameter for the report tables: name, label, value, unit, entered, source, range."""
    rows = []
    for k, v in m.parameters.items():
        info = (getattr(m, "param_info", None) or {}).get(k) or {}
        ent = info.get("entered") or {}
        if "duration" in ent:
            du = ent.get("duration_unit", m.time_unit if m.time_unit != "unspecified" else "time")
            entered = f"{ent['duration']:g} {du + 's' if du in TIME_UNITS else 'time units'} (duration)"
        elif "unit" in ent and ent.get("unit") != info.get("unit"):
            entered = f"{ent['value']:g} {ent['unit']}"
        else:
            entered = ""
        lo, hi = info.get("min"), info.get("max")
        rng = "" if lo is None and hi is None else f"{'' if lo is None else format(lo, 'g')} to {'' if hi is None else format(hi, 'g')}"
        rows.append(dict(name=k, label=info.get("label") or "", value=float(v), unit=info.get("unit") or "", entered=entered,
                         source=info.get("source") or "", range=rng))
    return rows
