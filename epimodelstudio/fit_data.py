"""Data for fitting: reading a CSV file, saying what each column measures, and keeping only what was mapped.

Decisions (18 Dec 2026): only the columns the researcher maps are kept; every other column is dropped when the file is read and only
their number is recorded, so a file with patient-level columns never reaches the project file or the bundle. The kept data carries two
SHA-256 checksums: of the original file (so the researcher can tell which file was used) and of the kept data (checked again whenever
the data is loaded from a project). Diagnostics use `summary()`, which holds counts and names but no values and no dates.

The data layer does not know the model. `validate_for_model` and `elapsed` connect it to one.
"""
import csv
import difflib
import hashlib
import io
import json
import math
import re

from . import fit_time as FT
from . import settings as ST
from .units import OBS_SPECIAL, UnitError

FORMAT = "epimodel-data"
VERSION = 1
MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "."}
SERIES_KEYS = {"column", "indicator", "name", "quantity"}
MAPPING_KEYS = {"time", "series", "filter", "sum_over", "indicator"}


def stock_parts(quantity, compartments):
    """The compartments a stock quantity adds up: ["I"] for a compartment, ["I", "R", "D"] for "I+R+D" (a sum of different compartments of the
    model read at the same time, for example cases = I + R + D). None when the text is not a compartment or such a sum."""
    if not isinstance(quantity, str):
        return None
    parts = [p.strip() for p in quantity.split("+")]
    if quantity in compartments:
        return [quantity]
    if len(parts) < 2 or len(set(parts)) != len(parts) or any(p not in compartments for p in parts):
        return None
    return parts


class DataError(ValueError):
    """The data file or its mapping cannot be used; the message says what to fix."""


# ---------------------------------------------------------------------------------------------------- reading the table
def _as_bytes(data):
    if isinstance(data, str):
        return data.encode("utf-8")
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    raise DataError("The data must be the contents of a CSV file (text or bytes).")


def read_table(data):
    """Parse a CSV file. Returns (headers, rows, source_sha256) with every cell as stripped text. The delimiter (comma, semicolon or tab)
    is detected. Raises DataError for a file that is too large, not UTF-8 text, empty, or has repeated or empty headings or ragged rows."""
    raw = _as_bytes(data)
    lim = ST.DATA
    if len(raw) > lim["max_bytes"]:
        raise DataError(f"The file is {len(raw):,} bytes; the limit is {lim['max_bytes']:,}.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DataError("The file is not UTF-8 text. Save it as CSV (UTF-8) from your spreadsheet program.") from None
    if not text.strip():
        raise DataError("The file is empty.")
    head = text[:4096]
    try:
        delim = csv.Sniffer().sniff(head, delimiters=",;\t").delimiter
    except csv.Error:
        delim = ","
    try:
        rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter=delim) if any(c.strip() for c in r)]
    except csv.Error as e:
        raise DataError(f"The file cannot be read as CSV: {e}.") from None
    if len(rows) < 2:
        raise DataError("The file needs a heading row and at least one row of data.")
    headers, body = rows[0], rows[1:]
    if len(headers) > lim["max_columns"]:
        raise DataError(f"The file has {len(headers)} columns; the limit is {lim['max_columns']}.")
    if len(body) > lim["max_rows"]:
        raise DataError(f"The file has {len(body)} rows of data; the limit is {lim['max_rows']}.")
    if any(not h for h in headers):
        raise DataError("A column heading is empty.")
    dup = sorted({h for h in headers if headers.count(h) > 1})
    if dup:
        raise DataError(f"The column heading {dup[0]!r} is used more than once.")
    for i, r in enumerate(body, 2):
        if len(r) != len(headers):
            raise DataError(f"Row {i} has {len(r)} cell(s) but the heading row has {len(headers)}.")
    return headers, body, hashlib.sha256(raw).hexdigest()


def _number(cell, where):
    """A cell as a float, or None when it is blank or marked missing (NA, N/A, -). Refuses decimal commas and non-finite numbers."""
    s = cell.strip()
    if s.lower() in MISSING:
        return None
    if re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?|[+-]?\d*,\d+", s):
        raise DataError(f"{where}: {cell!r} uses a comma inside a number. Write numbers with a point for decimals and no thousands separator.")
    try:
        v = float(s)
    except ValueError:
        raise DataError(f"{where}: {cell!r} is not a number.") from None
    if not math.isfinite(v):
        raise DataError(f"{where}: {cell!r} is not a finite number.")
    return v


def _check_mapping(mapping, headers):
    if not isinstance(mapping, dict):
        raise DataError("The mapping must be an object with 'time' and 'series'.")
    extra = sorted(set(mapping) - MAPPING_KEYS)
    if extra:
        raise DataError(f"Unknown mapping field {extra[0]!r}. Allowed: {', '.join(sorted(MAPPING_KEYS))}.")

    def col(name, what):
        if not isinstance(name, str) or name not in headers:
            close = difflib.get_close_matches(str(name), headers, n=1)
            raise DataError(f"{what}: there is no column {name!r}." + (f" Did you mean {close[0]!r}?" if close else f" Columns: {', '.join(headers)}."))
        return name
    tcol = col(mapping.get("time"), "Time column")
    series = mapping.get("series")
    if not isinstance(series, list) or not series:
        raise DataError("Map at least one data column in 'series'.")
    if len(series) > ST.DATA["max_series"]:
        raise DataError(f"At most {ST.DATA['max_series']} data columns can be mapped.")
    out, names, cols = [], set(), set()
    for i, s in enumerate(series, 1):
        if not isinstance(s, dict):
            raise DataError(f"Series {i} must be an object with 'column' and 'quantity'.")
        extra = sorted(set(s) - SERIES_KEYS)
        if extra:
            raise DataError(f"Series {i}: unknown field {extra[0]!r}. Allowed: {', '.join(sorted(SERIES_KEYS))}.")
        if "indicator" in s:
            if "column" in s:
                raise DataError(f"Series {i}: give either 'column' or 'indicator', not both.")
            s = dict(s, column=s["indicator"])
            s.pop("indicator")
        c = col(s.get("column"), f"Series {i}")
        if c == tcol:
            raise DataError(f"Series {i}: the time column {c!r} cannot also be a data column.")
        name = s.get("name", c)
        if not isinstance(name, str) or not name.strip() or len(name) > ST.DATA["max_name"]:
            raise DataError(f"Series {i}: the name must be text of 1 to {ST.DATA['max_name']} characters.")
        q = s.get("quantity")
        if not isinstance(q, str) or not q.strip():
            raise DataError(f"Series {i} ({name!r}): say what the column measures in 'quantity': a compartment name, one of "
                            f"{', '.join(OBS_SPECIAL)}.")
        if name in names or c in cols:
            raise DataError(f"Series {i}: the name {name!r} or the column {c!r} is used twice.")
        names.add(name); cols.add(c)
        out.append(dict(column=c, name=name.strip(), quantity=q.strip()))
    return tcol, out


# ---------------------------------------------------------------------------------------------------- long format
def _long(headers, rows, mapping):
    """Turn a long-format table (one row per date and group, or per date and indicator) into the wide table the rest of the reader expects,
    using the choices the researcher made in the mapping: 'filter' (keep one group), 'sum_over' (add groups up, after confirming them) and
    'indicator' (a column that names what each row measures). Returns (headers, rows, mapping, reading, notes); `reading` records the choices
    and the counts of rows used and left out, and goes into the data record and its checksum."""
    if not isinstance(mapping, dict) or not any(k in mapping for k in ("filter", "sum_over", "indicator")):
        return headers, rows, mapping, {}, []

    def col(name, what):
        if not isinstance(name, str) or name not in headers:
            close = difflib.get_close_matches(str(name), headers, n=1)
            raise DataError(f"{what}: there is no column {name!r}." + (f" Did you mean {close[0]!r}?" if close else f" Columns: {', '.join(headers)}."))
        return headers.index(name)
    tname = mapping.get("time")
    ti = col(tname, "Time column")
    reading, notes, used = dict(rows_in_file=len(rows)), [], {tname}
    ind = mapping.get("indicator")
    flt = mapping.get("filter") or []
    if isinstance(flt, dict):
        flt = [flt]
    if not isinstance(flt, list) or len(flt) > 3:
        raise DataError("'filter' must be one {column, value} object or a list of at most three.")
    reading["filters"] = []
    for f in flt:
        if not isinstance(f, dict) or set(f) != {"column", "value"} or not isinstance(f["value"], str):
            raise DataError("Each filter must look like {\"column\": \"province\", \"value\": \"Western Cape\"}.")
        i = col(f["column"], "Filter column")
        found = sorted({r[i] for r in rows})
        if f["value"] not in found:
            close = difflib.get_close_matches(f["value"], found, n=1)
            raise DataError(f"Filter: column {f['column']!r} has no value {f['value']!r}." + (f" Did you mean {close[0]!r}?" if close else
                            f" Values found: {', '.join(found[:12])}{' ...' if len(found) > 12 else ''}."))
        rows = [r for r in rows if r[i] == f["value"]]
        used.add(f["column"])
        reading["filters"].append(dict(column=f["column"], value=f["value"]))
    reading["rows_after_filter"] = len(rows)
    ser = mapping.get("series")
    if not isinstance(ser, list) or not ser:
        raise DataError("Map at least one data column in 'series'.")
    summ = mapping.get("sum_over")
    if summ is not None:
        if not isinstance(summ, dict) or set(summ) != {"column", "groups"} or not isinstance(summ["groups"], list):
            raise DataError("'sum_over' must look like {\"column\": \"province\", \"groups\": [\"A\", \"B\"]}: the groups you have checked "
                            "do not overlap (a national row next to its provinces would be counted twice).")
        gi = col(summ["column"], "Sum column")
        found = sorted({r[gi] for r in rows})
        if sorted(summ["groups"]) != found:
            raise DataError(f"Sum: the groups in column {summ['column']!r} are {', '.join(found)}; you confirmed {', '.join(map(str, summ['groups'])) or 'none'}. "
                            "Confirm exactly the groups that are there, and remove any group that contains the others (such as a total).")
        used.add(summ["column"])
        if ind:
            if not isinstance(ind, dict) or set(ind) != {"column", "value_column"}:
                raise DataError("'indicator' must look like {\"column\": \"indicator\", \"value_column\": \"value\"}.")
            ii, vi = col(ind["column"], "Indicator column"), col(ind["value_column"], "Value column")
            by_ti = {}                                                                  # (date, indicator) -> {group: value text}
            order_t, order_i = [], []
            for r in rows:
                key = (r[ti], r[ii])
                if r[gi] in by_ti.setdefault(key, {}):
                    raise DataError(f"The date {r[ti]!r} appears twice for group {r[gi]!r} and indicator {r[ii]!r}. Add a filter for the column that tells these rows apart.")
                by_ti[key][r[gi]] = r[vi]
                if r[ti] not in order_t:
                    order_t.append(r[ti])
                if r[ii] not in order_i:
                    order_i.append(r[ii])
            long_rows = []
            for (t, nm), grp in by_ti.items():
                miss = [g for g in found if g not in grp]
                if miss:
                    raise DataError(f"Sum: the date {t!r} for indicator {nm!r} has no row for {', '.join(miss)}. A total over a changing set of groups is not a total; "
                                    "add the rows (with a value or NA) or filter to one group.")
                vals = [_number(grp[g], f"Date {t!r}, group {g!r}, indicator {nm!r}") for g in found]
                tot = None if any(v is None for v in vals) else sum(vals)
                long_rows.append([t, nm, "" if tot is None else (repr(int(tot)) if tot == int(tot) else repr(tot))])
            rows = long_rows
            headers = [tname, ind["column"], ind["value_column"]]
            ti = 0
            reading["sum_over"] = dict(column=summ["column"], groups=found, rows_summed=reading["rows_after_filter"])
            notes.append(f"Summed over {len(found)} groups of {summ['column']!r} for each indicator and date; a missing value in any group makes that total missing.")
            summ = None
        else:
            vcols = [col(s.get("column", s.get("indicator")), "Series") for s in ser]
            by = {}
            for r in rows:
                by.setdefault(r[ti], {})[r[gi]] = r
            for t in by:
                miss = [g for g in found if g not in by[t]]
                if miss:
                    raise DataError(f"Sum: the date {t!r} has no row for {', '.join(miss)}. A total over a changing set of groups is not a total; "
                                    "add the rows (with a value or NA) or filter to one group.")
            new = []
            for t in by:
                r0 = list(next(iter(by[t].values())))
                for j in vcols:
                    vals = [_number(by[t][g][j], f"Date {t!r}, group {g!r}, column {headers[j]!r}") for g in found]
                    if any(v is None for v in vals):
                        r0[j] = ""
                    else:
                        tot = sum(vals)
                        r0[j] = repr(int(tot)) if tot == int(tot) else repr(tot)
                new.append(r0)
            rows = new
            reading["sum_over"] = dict(column=summ["column"], groups=found, rows_summed=reading["rows_after_filter"])
            notes.append(f"Summed over {len(found)} groups of {summ['column']!r}; a date with a missing value in any group has a missing total.")
    if ind:
        if not isinstance(ind, dict) or set(ind) != {"column", "value_column"}:
            raise DataError("'indicator' must look like {\"column\": \"indicator\", \"value_column\": \"value\"}.")
        ii, vi = col(ind["column"], "Indicator column"), col(ind["value_column"], "Value column")
        used |= {ind["column"], ind["value_column"]}
        want = {s.get("indicator") for s in ser}
        if None in want:
            raise DataError("With 'indicator', map each series by 'indicator' (the value in the indicator column), not by 'column'.")
        names = []
        for r in rows:
            if r[ii] not in names:
                names.append(r[ii])
        wide, times = {}, []
        for k, r in enumerate(rows, 1):
            key = (r[ti], r[ii])
            if key in wide:
                raise DataError(f"The date {r[ti]!r} appears twice for indicator {r[ii]!r}. Add a filter (for example one province) or a sum over the groups.")
            wide[key] = r[vi]
            if r[ti] not in times:
                times.append(r[ti])
        for w in want:
            if w not in names:
                close = difflib.get_close_matches(str(w), names, n=1)
                raise DataError(f"Indicator {w!r} is not in column {ind['column']!r}." + (f" Did you mean {close[0]!r}?" if close else f" Found: {', '.join(names)}."))
        headers2 = [tname] + [n for n in names if n in want]
        rows2 = [[t] + [wide.get((t, n), "") for n in headers2[1:]] for t in times]
        blanks = sum(1 for r in rows2 for c in r[1:] if c == "")
        if blanks:
            notes.append(f"{blanks} date and indicator combination(s) have no row; they are treated as missing, never as zero.")
        reading["indicator"] = dict(column=ind["column"], value_column=ind["value_column"], used=[n for n in names if n in want])
        mapping = dict(time=tname, series=[dict(s, column=s["indicator"]) for s in ser])
        for s in mapping["series"]:
            s.pop("indicator")
        headers, rows = headers2, rows2
    else:
        headers, rows = headers, rows
        used |= {s.get("column") for s in ser}
    reading["rows_used"] = len(rows)
    reading["rows_left_out_by_filter"] = reading["rows_in_file"] - reading["rows_after_filter"]
    reading["columns_used"] = sorted(used - {None})
    return headers, rows, mapping, reading, notes


def _repeat_hint(headers, rows, ti):
    """A message for a file whose time column repeats: name the columns that look like the group or indicator column."""
    cands = []
    for j, h in enumerate(headers):
        if j == ti:
            continue
        vals = [r[j] for r in rows]
        if all(_try_float(v) is None for v in vals if v.strip().lower() not in MISSING) and 2 <= len(set(vals)) < len(vals):
            cands.append(f"{h!r} ({len(set(vals))} values)")
    return ("This looks like a long-format file (one row per date and group or indicator). " + ("Columns that could name the group or "
            f"indicator: {', '.join(cands)}. " if cands else "") + "Use 'filter' to keep one group, 'sum_over' to add groups up, or 'indicator' "
            "when a column says what each row measures.")


def _try_float(v):
    try:
        return float(v)
    except ValueError:
        return None


def inspect_csv(data):
    """A first look at a CSV file, before any mapping: headings, the first rows, what kind of values each column holds (date, number or text),
    the column that probably holds the time, and a hint when the time column repeats (a long-format file). Nothing is kept."""
    headers, rows, src = read_table(data)
    cols = []
    for j, h in enumerate(headers):
        vals = [r[j] for r in rows if r[j].strip().lower() not in MISSING]
        nums = [_try_float(v) for v in vals]
        if vals and all(n is not None for n in nums):
            kind = "number"
        else:
            kind = "date" if vals and all(_is_date(v) for v in vals) else "text"
        distinct = sorted({v.strip() for v in vals})
        cols.append(dict(name=h, kind=kind, missing=len(rows) - len(vals),
                         values=distinct if kind == "text" and len(distinct) <= ST.FITJOB["max_group_values"] else None))      # the groups of a text column, for the group choices
    ti = next((j for j, c in enumerate(cols) if c["kind"] == "date"), None)
    if ti is None:
        for j, c in enumerate(cols):
            if c["kind"] == "number" and all(r[j].strip() for r in rows):
                nums = [float(r[j]) for r in rows]
                if all(b > a for a, b in zip(nums, nums[1:])):
                    ti = j
                    break
    hint = None
    if ti is not None and len({r[ti] for r in rows}) < len(rows):
        hint = _repeat_hint(headers, rows, ti)
    return dict(headers=headers, columns=cols, preview=rows[:ST.FITJOB["preview_rows"]], n_rows=len(rows), source_sha256=src,
                time_column=headers[ti] if ti is not None else None, repeats_hint=hint)


def _is_date(v):
    try:
        FT._parse_one(v)
        return True
    except UnitError:
        return False


# ---------------------------------------------------------------------------------------------------- the dataset
def _plain(v):
    """A count as the checksum sees it: 37.0 and 37 are the same number. A browser writes 37.0 as 37, so a record that went through one must still verify."""
    return int(v) if isinstance(v, float) and math.isfinite(v) and v == int(v) else v


def _digest(time, time_unit, series, reading=None):
    time = [float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else t for t in time]   # 0 and 0.0 are the same time: a browser writes 0.0 as 0
    body = dict(time=time, time_unit=time_unit, series=[dict(name=s["name"], quantity=s["quantity"], values=[_plain(v) for v in s["values"]]) for s in series])
    if reading:
        body["reading"] = reading                                                   # how a long file was read is part of what the data is
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Dataset:
    """Mapped data ready for fitting: a time column and one or more series, with checksums. Build one with `load_csv`."""

    def __init__(self, time, time_unit, series, source_sha256, columns_dropped=0, notes=None, reading=None):
        self.time, self.time_unit, self.series = list(time), time_unit, [dict(s) for s in series]
        self.reading = dict(reading or {})
        self.source_sha256, self.columns_dropped, self.notes = source_sha256, int(columns_dropped), list(notes or [])
        self.data_sha256 = _digest(self.time, self.time_unit, self.series, self.reading)

    # ---- what is stored in a project file or a bundle
    def to_dict(self):
        return dict(format=FORMAT, version=VERSION, time=self.time, time_unit=self.time_unit, series=self.series,
                    source_sha256=self.source_sha256, data_sha256=self.data_sha256, columns_dropped=self.columns_dropped, notes=self.notes, reading=self.reading)

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict) or d.get("format") != FORMAT:
            raise DataError("This is not a data record written by this program.")
        if d.get("version") != VERSION:
            raise DataError(f"The data record is version {d.get('version')!r}; this program reads version {VERSION}.")
        try:
            ds = cls(d["time"], d["time_unit"], d["series"], d["source_sha256"], d.get("columns_dropped", 0), d.get("notes"), d.get("reading"))
        except (KeyError, TypeError) as e:
            raise DataError(f"The data record is incomplete or damaged ({e}).") from None
        if ds.data_sha256 != d.get("data_sha256"):
            raise DataError("The data does not match its checksum: the record was edited or damaged. Import the original file again.")
        return ds

    def summary(self):
        """Counts and names only: no values and no dates, so it is safe to put in a diagnostics text."""
        return dict(rows=len(self.time), series=[dict(name=s["name"], quantity=s["quantity"], missing=sum(v is None for v in s["values"]))
                                                 for s in self.series],
                    columns_dropped=self.columns_dropped, source_sha256=self.source_sha256, data_sha256=self.data_sha256)

    # ---- connecting to a model
    def validate_for_model(self, model):
        """Each series must measure a compartment of the model or one of the special flows. Returns notes; raises DataError otherwise."""
        bad = [(s["name"], s["quantity"]) for s in self.series if s["quantity"] not in OBS_SPECIAL and stock_parts(s["quantity"], model.compartments) is None]
        if bad:
            raise DataError(f"Series {bad[0][0]!r} measures {bad[0][1]!r}, which is not a compartment of the model ({', '.join(model.compartments)}), "
                            f"a sum of different compartments written like I+R+D, or one of {', '.join(OBS_SPECIAL)}.")
        return []

    def elapsed(self, model, origin_index=0):
        """Elapsed time in the model's time unit, model time zero at row `origin_index`. Returns (t, notes)."""
        try:
            return FT.elapsed_model_time(self.time, model, self.time_unit, origin_index)
        except UnitError as e:
            raise DataError(str(e)) from None

    def suggest_time_unit(self):
        try:
            return FT.suggest_time_unit(self.time, self.time_unit)
        except UnitError as e:
            raise DataError(str(e)) from None


def load_csv(data, mapping, numeric_time_unit=None):
    """Read a CSV file and keep only the mapped columns.

    mapping = {"time": "date", "series": [{"column": "cases", "name": "weekly cases", "quantity": "new_infections"}, ...]}.
    A numeric time column needs `numeric_time_unit` (hour, day, week, month or year). Blank cells and NA, N/A or - are missing values and
    are kept as None. Negative values are refused; non-integers and falling cumulative series are noted. Returns a Dataset."""
    headers, rows, src = read_table(data)
    n_headers = len(headers)
    headers, rows, mapping, reading, long_notes = _long(headers, rows, mapping)
    tcol, series = _check_mapping(mapping, headers)
    ti = headers.index(tcol)
    raw_time = [r[ti] for r in rows]
    if any(t.lower() in MISSING for t in raw_time):
        bad = next(i for i, t in enumerate(raw_time, 2) if t.lower() in MISSING)
        raise DataError(f"Row {bad}: the time cell is empty. Every row needs a time.")
    numeric = []
    for t in raw_time:
        try:
            numeric.append(float(t))
        except ValueError:
            numeric.append(None)
    if all(v is not None for v in numeric):
        time, tu = numeric, numeric_time_unit
    else:
        time, tu = raw_time, None
    try:
        FT.to_days(time, tu)
    except UnitError as e:
        if "strictly increasing" in str(e) and len(set(raw_time)) < len(raw_time) and not reading:
            raise DataError(f"Time column {tcol!r}: a date repeats. " + _repeat_hint(headers, rows, ti)) from None
        raise DataError(f"Time column {tcol!r}: {e}") from None
    notes = list(long_notes)
    kept = []
    for s in series:
        ci = headers.index(s["column"])
        vals = [_number(r[ci], f"Row {i}, column {s['column']!r}") for i, r in enumerate(rows, 2)]
        present = [v for v in vals if v is not None]
        if len(present) < 2:
            raise DataError(f"Column {s['column']!r} has fewer than two values.")
        if min(present) < 0:
            raise DataError(f"Column {s['column']!r} has a negative value ({min(present):g}); counts and prevalences cannot be negative.")
        if any(v != int(v) for v in present):
            notes.append(f"{s['name']}: some values are not whole numbers; a count model such as Poisson needs whole numbers.")
        if s["quantity"] == "cumulative_new_infections" and any(b < a for a, b in zip(present, present[1:])):
            notes.append(f"{s['name']}: the cumulative series falls somewhere; a cumulative count should never decrease.")
        if len(present) < len(vals):
            notes.append(f"{s['name']}: {len(vals) - len(present)} of {len(vals)} values are missing; they are skipped when fitting.")
        kept.append(dict(s, values=vals))
    dropped = (n_headers - len(reading["columns_used"])) if reading else len(headers) - 1 - len(series)
    if dropped:
        notes.append(f"{dropped} other column(s) in the file were not mapped and were dropped; nothing from them is kept.")
    return Dataset(time, tu, kept, src, dropped, notes, reading)
