"""Time for fitting: turning the time column of a data file into elapsed time in the model's own time unit.

Rules (decided 18 Dec 2026): model time zero is the first data date unless the caller gives another origin; the model needs a declared time
unit; a numeric time column must come with its unit and is never guessed; a calendar month or year is treated as a mean length (30.44 and
365.25 days) and the result says so. Nothing here reads a file: the caller passes the column as a list of values.
"""
import datetime
import math

from .units import TIME_UNITS, UnitError

MEAN_LENGTH_UNITS = ("month", "year")


def _parse_one(v):
    if isinstance(v, datetime.datetime):
        return v
    if isinstance(v, datetime.date):
        return datetime.datetime(v.year, v.month, v.day)
    if isinstance(v, str):
        s = v.strip()
        try:
            return datetime.datetime.fromisoformat(s)
        except ValueError:
            raise UnitError(f"The time value {v!r} is not a date or time in the form 2020-03-01 or 2020-03-01T12:00. "
                            "For plain numbers, say which unit they are in.") from None
    raise UnitError(f"The time value {v!r} is neither a number nor a date.")


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def to_days(values, numeric_unit=None):
    """The time column as days since its first value. Dates are read as ISO text (or date objects); numbers need `numeric_unit`.
    Returns (days, notes). Raises UnitError for mixed types, a missing unit, non-finite numbers, or times that do not strictly increase."""
    values = list(values)
    if len(values) < 2:
        raise UnitError("At least two time values are needed.")
    notes = []
    if all(_is_number(v) for v in values):
        if numeric_unit is None:
            raise UnitError("The time column holds numbers. Say which unit they are in (" + ", ".join(TIME_UNITS) + "); it is not guessed.")
        if numeric_unit not in TIME_UNITS:
            raise UnitError(f"Unknown time unit {numeric_unit!r}. Use one of: {', '.join(TIME_UNITS)}.")
        if not all(math.isfinite(v) for v in values):
            raise UnitError("The time column has a value that is not a finite number.")
        days = [(float(v) - float(values[0])) * TIME_UNITS[numeric_unit] for v in values]
        if numeric_unit in MEAN_LENGTH_UNITS:
            notes.append(f"The time column is in {numeric_unit}s, taken as the mean length ({TIME_UNITS[numeric_unit]:.2f} days).")
    elif any(_is_number(v) for v in values):
        raise UnitError("The time column mixes numbers and dates.")
    else:
        parsed = [_parse_one(v) for v in values]
        if len({p.tzinfo is None for p in parsed}) > 1:
            raise UnitError("The time column mixes dates with and without a time zone.")
        days = [(p - parsed[0]).total_seconds() / 86400.0 for p in parsed]
    if any(b <= a for a, b in zip(days, days[1:])):
        raise UnitError("The time values must be in strictly increasing order, with no repeated time.")
    return days, notes


def elapsed_model_time(values, model, numeric_unit=None, origin_index=0):
    """Elapsed time in the model's own time unit, with model time zero at the value `origin_index` (default: the first).
    Returns (t, notes). The model must have a declared time unit."""
    tu = getattr(model, "time_unit", "unspecified")
    if tu not in TIME_UNITS:
        raise UnitError("The model's time unit is not declared. Declare it before fitting (for example \"time_unit\": \"day\"); "
                        "suggest_time_unit gives a starting point from the data.")
    days, notes = to_days(values, numeric_unit)
    if not 0 <= origin_index < len(days):
        raise UnitError("The origin is not one of the time values.")
    t0 = days[origin_index]
    if tu in MEAN_LENGTH_UNITS:
        notes.append(f"The model runs in {tu}s, taken as the mean length ({TIME_UNITS[tu]:.2f} days); calendar {tu}s differ from it.")
    return [(d - t0) / TIME_UNITS[tu] for d in days], notes


def spacing(values, numeric_unit=None):
    """How the observations are spaced: median gap in days, whether the gaps are regular (all within 15 % of the median, which allows
    calendar months), and the number of gaps."""
    days, _ = to_days(values, numeric_unit)
    gaps = sorted(b - a for a, b in zip(days, days[1:]))
    med = gaps[len(gaps) // 2] if len(gaps) % 2 else 0.5 * (gaps[len(gaps) // 2 - 1] + gaps[len(gaps) // 2])
    regular = all(abs(g - med) <= 0.15 * med for g in gaps)
    return dict(median_days=med, regular=regular, gaps=len(gaps))


def suggest_time_unit(values, numeric_unit=None):
    """The time unit nearest (on a log scale) to the data's median spacing, as a starting point. The researcher confirms it.
    Returns dict(unit, median_days, regular)."""
    sp = spacing(values, numeric_unit)
    unit = min(TIME_UNITS, key=lambda u: abs(math.log(sp["median_days"] / TIME_UNITS[u])))
    return dict(unit=unit, **sp)
