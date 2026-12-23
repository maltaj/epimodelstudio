"""Reproducibility: model files, hashes, and the run record written next to every report."""
import hashlib, json, os, platform, subprocess, sys, datetime
from . import settings as ST


def _params_out(m):
    """Parameters as written in the file: a bare number, or the entered form (value+unit or duration, with label/bounds/source)."""
    from . import units as U
    out = {}
    for k, v in m.parameters.items():
        info = (getattr(m, "param_info", None) or {}).get(k)
        if not info:
            out[k] = float(v); continue
        entered = info.get("entered")
        if entered:                                   # keep what the researcher wrote, unless the model value was changed since
            try:
                same = abs(U.resolve_parameter(entered, m.time_unit, m.pop_unit)[0] - float(v)) <= 1e-12 * max(1.0, abs(float(v)))
            except U.UnitError:
                same = False
            if same:
                out[k] = dict(entered); continue
        d = {"value": float(v)}
        for key in ("unit", "label", "min", "max", "source"):
            if info.get(key) is not None:
                d[key] = info[key]
        out[k] = d if len(d) > 1 else float(v)
    return out


def model_to_dict(m):
    """The model as written to the file. Fields that are not used (units, observations) are left out, so a model without them is
    written exactly as in format v1."""
    d = dict(
        name=m.name, compartments=list(m.compartments), parameters=_params_out(m),
        flows=[dict(src=f.src, dst=f.dst, rate=f.rate, infection=bool(f.infection), label=f.label) for f in m.flows],
        infected=list(m.infected), init={k: float(v) for k, v in m.init.items()}, t_end=float(m.t_end), sweep=m.sweep,
        positions={k: [float(a) for a in v] for k, v in m.positions.items()} if m.positions else None)
    if getattr(m, "time_unit", "unspecified") != "unspecified": d["time_unit"] = m.time_unit
    if getattr(m, "pop_unit", "unspecified") != "unspecified": d["population_unit"] = m.pop_unit
    if getattr(m, "observations", None): d["observations"] = [dict(o) for o in m.observations]
    return d


def model_from_dict(d):
    """Build a Model from the file's model dict (formats v1 and v2). Unit conversions and durations are resolved here."""
    from .model import Model
    from .validate import ModelError
    from . import units as U
    tu, pu = d.get("time_unit", "unspecified"), d.get("population_unit", "unspecified")
    try:
        U.check_unit_names(tu, pu)
    except U.UnitError as e:
        raise ModelError(str(e)) from None
    params, info = {}, {}
    for k, entry in d["parameters"].items():
        try:
            v, inf = U.resolve_parameter(entry, tu, pu)
        except U.UnitError as e:
            raise ModelError(f"Parameter '{k}': {e}") from None
        params[k] = v
        if inf: info[k] = inf
    return Model(d["name"], d["compartments"], params, d["flows"], d["infected"], d["init"], t_end=d["t_end"], sweep=d.get("sweep"),
                 positions={k: tuple(v) for k, v in d["positions"].items()} if d.get("positions") else None,
                 time_unit=tu, pop_unit=pu, param_info=info, observations=d.get("observations"))


def hash_dict(m):
    """What the hash covers: the mathematics (names, engine parameter values, flows, infected, initial state, horizon) plus the declared
    units, because a different unit changes the meaning. Labels, bounds, sources, observations and layout are NOT covered. A model with no
    unit information gives exactly the v1 dictionary, so v1 hashes remain valid."""
    d = dict(
        name=m.name, compartments=list(m.compartments), parameters={k: float(v) for k, v in m.parameters.items()},
        flows=[dict(src=f.src, dst=f.dst, rate=f.rate, infection=bool(f.infection), label=f.label) for f in m.flows],
        infected=list(m.infected), init={k: float(v) for k, v in m.init.items()}, t_end=float(m.t_end), sweep=m.sweep)
    if getattr(m, "time_unit", "unspecified") != "unspecified": d["time_unit"] = m.time_unit
    if getattr(m, "pop_unit", "unspecified") != "unspecified": d["population_unit"] = m.pop_unit
    units = {k: i["unit"] for k, i in (getattr(m, "param_info", None) or {}).items() if i.get("unit")}
    if units: d["units"] = units
    return d


def _canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"))


def model_hash(m):
    """SHA-256 of the mathematical content of the model and its declared units (see hash_dict). Layout positions are excluded: moving a
    box does not change a result."""
    if isinstance(m, dict):
        m = model_from_dict(m)
    return hashlib.sha256(_canonical(hash_dict(m)).encode()).hexdigest()


def model_to_doc(m):
    """The model file as a dict: schema, engine version, hash and the model itself."""
    return {"schema": ST.SCHEMA, "scope": "population", "engine_version": ST.ENGINE_VERSION, "hash": model_hash(m), "model": model_to_dict(m)}


def save_model(m, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(model_to_doc(m), fh, indent=1)
    return path


def model_from_doc(doc):
    """Build a Model from a model file's content (format 1 or 2). Raises ModelError for anything that is not a valid model file."""
    from .validate import ModelError
    if not isinstance(doc, dict):
        raise ModelError("A model file must be a JSON object.")
    if doc.get("schema") not in ST.SCHEMAS_ACCEPTED:
        raise ModelError(f"Unknown model file format {doc.get('schema')!r}; expected one of {list(ST.SCHEMAS_ACCEPTED)}.")
    if doc.get("scope", "population") not in ST.SCOPES_ACCEPTED:
        raise ModelError(f"This model file has scope {doc.get('scope')!r}; this version of the tool handles only {list(ST.SCOPES_ACCEPTED)} models.")
    if not isinstance(doc.get("model"), dict):
        raise ModelError("The model file has no 'model' section.")
    try:
        m = model_from_dict(doc["model"])
    except (KeyError, TypeError, AttributeError) as e:         # a malformed section, reported as a model error instead of crashing the caller
        raise ModelError(f"The model section is incomplete or malformed ({type(e).__name__}: {e}).") from None
    if doc.get("hash") and doc["hash"] != model_hash(m):
        m.warnings.append("This model file was edited after it was exported (its stored hash no longer matches its content).")
    if doc.get("schema") == "epimodel-model/1":
        m.warnings.append("This model file uses the older format without units: results are in unspecified time and population units. "
                          "Saving it again writes the current format; add \"time_unit\" and parameter units to make the units explicit.")
    return m


def load_model(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    return model_from_doc(doc)


def _ver(mod):
    try: return __import__(mod).__version__
    except Exception: return "unknown"


def _latex_version():
    try:
        out = subprocess.run(["pdflatex", "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10).stdout.splitlines()
        return out[0] if out else "not found"
    except Exception:
        return "not available"


def results_digest(r):
    """Fingerprint of the headline numbers (8 significant digits): two runs that agree give the same digest."""
    import numpy as np
    def rd(v): return float(f"{float(v):.8g}")
    key = dict(R0=rd(r["R0num"]), dfe=[rd(v) for v in r["dfe_num"]],
               eig_FmV=sorted(round(float(z.real), 6) for z in r["eig_FmV"]),
               endemic=[rd(v) for v in r["ee_num"]],
               verification=[(x["key"], x["status"]) for x in r["verif"]["rows"]])
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest(), key


def run_record(m, r):
    digest, _ = results_digest(r)
    return dict(
        engine=dict(name="epimodelstudio", version=ST.ENGINE_VERSION),
        created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        model=dict(name=m.name, hash_sha256=model_hash(m), file="model.json", time_unit=m.time_unit, population_unit=m.pop_unit),
        results_digest_sha256=digest,
        limits_reached=[dict(x) for x in r.get("limits_hit", [])],
        environment=dict(python=sys.version.split()[0], platform=platform.platform(), numpy=_ver("numpy"), scipy=_ver("scipy"),
                         sympy=_ver("sympy"), matplotlib=_ver("matplotlib"), latex=_latex_version()),
        settings=dict(simulation=ST.SIM, equilibrium_search=ST.EQUILIBRIUM, timeouts=ST.TIMEOUTS, verification=ST.VERIFY,
                      bifurcation=ST.BIFURCATION, lyapunov_evidence=ST.LYAPUNOV_EVIDENCE, validation=ST.VALIDATION),
        notes=["All random sampling uses fixed seeds, so a rerun with the same versions gives identical numbers.",
               "Symbolic steps have wall-clock limits (settings.timeouts). On a much slower machine a step could time out and fall back to a "
               "numerical method; the report would then label that result CHECKED NUMERICALLY instead of DERIVED."])


def fit_entry(model, fit):
    """The part of the run record that points at the fit: its label, hashes and the hash of the model before the fitted values were put in."""
    return dict(label=fit["label"], fit_record_sha256=fit["fit_record_sha256"], model_before_fit_hash_sha256=model_hash(model),
                files=dict(fit_record="fit_record.json", model_before_fit="model_before_fit.json"))


def write_fit_files(model, fit, outdir):
    """`fit_record.json` (data embedded, so no separate data file) and `model_before_fit.json` (the model the fit was made on;
    model.json holds the model with the fitted values put in)."""
    save_model(model, os.path.join(outdir, "model_before_fit.json"))
    json.dump(fit, open(os.path.join(outdir, "fit_record.json"), "w", encoding="utf-8"), indent=1, default=str)


def write_record(m, r, outdir, rec=None):
    save_model(m, os.path.join(outdir, "model.json"))
    rec = rec or run_record(m, r)
    json.dump(rec, open(os.path.join(outdir, "run_record.json"), "w", encoding="utf-8"), indent=1, default=str)
    return rec


def appendix_items(rec):
    """(label, value) rows for the reproducibility appendix of the report."""
    e, st = rec["environment"], rec["settings"]
    return [
        ("Engine", f"epimodelstudio {rec['engine']['version']}"),
        ("Created (UTC)", rec["created_utc"]),
        ("Model hash (SHA-256)", rec["model"]["hash_sha256"]),
        ("Results digest (SHA-256)", rec["results_digest_sha256"]),
        ("Software", f"Python {e['python']}, NumPy {e['numpy']}, SciPy {e['scipy']}, SymPy {e['sympy']}, Matplotlib {e['matplotlib']}; {e['latex']}"),
        ("Simulation", f"{st['simulation']['method']}, rtol {st['simulation']['rtol']:g}, atol {st['simulation']['atol']:g}"),
        ("Equilibrium search", f"integrate {st['equilibrium_search']['long_run_factor']}x the time horizon "
                               f"({st['equilibrium_search']['method']}, rtol {st['equilibrium_search']['rtol']:g}), then polish with fsolve (xtol {st['equilibrium_search']['xtol']:g})"),
        ("Symbolic time limits", f"R0 eigenvalues {st['timeouts']['r0_eigenvalues_s']} s; endemic equilibrium {st['timeouts']['endemic_solve_s']} s; "
                                 f"Routh-Hurwitz determinants {st['timeouts']['hurwitz_symbolic_s']} s; sensitivity {st['timeouts'].get('sensitivity_s', 'none')} s"),
        ("Time limits reached", "none" if not rec.get("limits_reached") else "; ".join(f"{x['step']} (limit {x['limit_s']:g} s)" for x in rec["limits_reached"])),
        ("Verification sampling", f"{st['verification']['n_param_sets']} random parameter sets, each parameter multiplied by a random factor between exp(-{st['verification']['spread']}) and exp({st['verification']['spread']}), seed {st['verification']['seed']}; "
                                  f"solver agreement tolerance {st['verification']['solver_agreement_tol']:g}"),
        ("Bifurcation search", f"{st['bifurcation']['multistart']} random starts, seed {st['bifurcation']['seed']}"),
        ("Lyapunov evidence", f"{st['lyapunov_evidence']['samples']} samples x {st['lyapunov_evidence']['trials']} trials, seed {st['lyapunov_evidence']['seed']}"),
    ]


def reproduce(path):
    """Rerun the analysis stored next to a report (a run directory, or its run_record.json) and compare it with the record.
    Returns dict(status, same_model, same_digest, differences)."""
    from .report import analyse
    d = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
    rec = json.load(open(os.path.join(d, "run_record.json"), encoding="utf-8"))
    m = load_model(os.path.join(d, "model.json"))
    diffs = []
    same_model = model_hash(m) == rec["model"]["hash_sha256"]
    if not same_model: diffs.append("the model file no longer matches the model hash in the run record")
    r = analyse(m)
    digest, key = results_digest(r)
    same = digest == rec["results_digest_sha256"]
    now = run_record(m, r)["environment"]
    for k, v in rec["environment"].items():
        if now.get(k) != v: diffs.append(f"environment differs: {k}: recorded {v!r}, now {now.get(k)!r}")
    lim_then = [x["step"] for x in rec.get("limits_reached", [])]; lim_now = [x["step"] for x in r.get("limits_hit", [])]
    if lim_then: diffs.append("a symbolic step reached its time limit in the recorded run: " + ", ".join(lim_then))
    if lim_now: diffs.append("a symbolic step reached its time limit in this run: " + ", ".join(lim_now))
    if rec["engine"]["version"] != ST.ENGINE_VERSION:
        diffs.append(f"engine version differs: recorded {rec['engine']['version']}, now {ST.ENGINE_VERSION}")
    fit_status = None
    if os.path.isfile(os.path.join(d, "fit_record.json")):
        fit_status, fit_rows = _verify_fit(d, rec)
        for row in fit_rows:
            if row["status"] != "pass": diffs.append(f"fit: {row['name']} ({row.get('detail', '')})")
    ok = same and same_model and fit_status in (None, "REPRODUCED")
    return dict(status="REPRODUCED" if ok else "DIFFERS", same_model=same_model, same_digest=same,
                fit_status=fit_status, differences=diffs, digest=digest, key=key)


def _verify_fit(d, rec):
    """Check the stored fit record against the stored model before the fit. Returns (REPRODUCED or DIFFERS, rows)."""
    from . import fit_record as FRC
    fit = json.load(open(os.path.join(d, "fit_record.json"), encoding="utf-8"))
    row = lambda name, ok, detail="": dict(key="bundle", name=name, status="pass" if ok else "FAIL", detail=detail)
    try:
        mb = load_model(os.path.join(d, "model_before_fit.json"))
    except Exception as e:
        return "DIFFERS", [row("The model before the fit is present and readable", False, str(e))]
    pointer = rec.get("fit") or {}
    rows = [row("The run record points at this fit record", pointer.get("fit_record_sha256") == fit.get("fit_record_sha256"))]
    v = FRC.verify(fit, mb)
    rows += v["rows"]
    return ("REPRODUCED" if all(x["status"] == "pass" for x in rows) else "DIFFERS"), rows
