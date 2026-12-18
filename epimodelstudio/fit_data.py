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
SERIES_KEYS = {"column", "name", "quantity"}
MAPPING_KEYS = {"time", "series"}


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


# ---------------------------------------------------------------------------------------------------- the dataset
def _digest(time, time_unit, series):
    body = dict(time=time, time_unit=time_unit, series=[dict(name=s["name"], quantity=s["quantity"], values=s["values"]) for s in series])
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Dataset:
    """Mapped data ready for fitting: a time column and one or more series, with checksums. Build one with `load_csv`."""

    def __init__(self, time, time_unit, series, source_sha256, columns_dropped=0, notes=None):
        self.time, self.time_unit, self.series = list(time), time_unit, [dict(s) for s in series]
        self.source_sha256, self.columns_dropped, self.notes = source_sha256, int(columns_dropped), list(notes or [])
        self.data_sha256 = _digest(self.time, self.time_unit, self.series)

    # ---- what is stored in a project file or a bundle
    def to_dict(self):
        return dict(format=FORMAT, version=VERSION, time=self.time, time_unit=self.time_unit, series=self.series,
                    source_sha256=self.source_sha256, data_sha256=self.data_sha256, columns_dropped=self.columns_dropped, notes=self.notes)

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict) or d.get("format") != FORMAT:
            raise DataError("This is not a data record written by this program.")
        if d.get("version") != VERSION:
            raise DataError(f"The data record is version {d.get('version')!r}; this program reads version {VERSION}.")
        try:
            ds = cls(d["time"], d["time_unit"], d["series"], d["source_sha256"], d.get("columns_dropped", 0), d.get("notes"))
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
        bad = [(s["name"], s["quantity"]) for s in self.series if s["quantity"] not in model.compartments and s["quantity"] not in OBS_SPECIAL]
        if bad:
            raise DataError(f"Series {bad[0][0]!r} measures {bad[0][1]!r}, which is not a compartment of the model ({', '.join(model.compartments)}) "
                            f"or one of {', '.join(OBS_SPECIAL)}.")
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
        raise DataError(f"Time column {tcol!r}: {e}") from None
    notes = []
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
    dropped = len(headers) - 1 - len(series)
    if dropped:
        notes.append(f"{dropped} other column(s) in the file were not mapped and were dropped; nothing from them is kept.")
    return Dataset(time, tu, kept, src, dropped, notes)
