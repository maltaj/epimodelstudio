"""A whole fit as one job: read the job document, fit, profile the intervals, sample the region, test identifiability, build the fit record and write the
report at the fitted values. Used by `python -m epimodelstudio fit job.json out/` and by the web server's fit jobs.

Job document (JSON):
  schema    "epimodelstudio-fit-job/1"
  model     a model document (as for `run`)
  data      a data record (`Dataset.to_dict()`, as returned by the data routes)
  spec      the fit specification (series, noise, reporting fraction, anchor ...)
  settings  which quantities are fitted, with bounds and starts (`fit_opt` settings); `time_budget_s` is set by `options`
  options   profile, region, identifiability (true/false), level, n_sets, ident_points, time_budget_s (the whole job; the report is written within it)
"""
import json
import os
import time

from . import fit_data as FD, fit_ident as ID, fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_record as FR, fit_region as RG, repro, settings as ST

SCHEMA = "epimodelstudio-fit-job/1"
OPTION_KEYS = {"profile", "region", "identifiability", "level", "n_sets", "ident_points", "time_budget_s"}
STAGES = [("fit", "Fitting"), ("profile", "Profile intervals"), ("region", "Sampling the likelihood region"), ("identifiability", "Identifiability test"),
          ("record", "Building the fit record"), ("report", "Writing the report")]
WEIGHT = dict(fit=0.25, profile=0.35, region=0.15, identifiability=0.05, record=0.02, report=0.18)       # share of the progress bar, not of the time


class JobError(ValueError):
    """The job document cannot be used; the message says what to change."""


def _num(opts, key, lo, hi, default, whole=False):
    v = opts.get(key, default)
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v != v:
        raise JobError(f"options.{key} must be a number.")
    if whole and v != int(v):
        raise JobError(f"options.{key} must be a whole number.")
    if not lo <= v <= hi:
        raise JobError(f"options.{key} must be between {lo:g} and {hi:g}.")
    return int(v) if whole else float(v)


def clean_options(opts, max_budget_s=None):
    opts = {} if opts is None else opts
    if not isinstance(opts, dict):
        raise JobError("options must be an object.")
    extra = sorted(set(opts) - OPTION_KEYS)
    if extra:
        raise JobError(f"Unknown option {extra[0]!r}. Allowed: {', '.join(sorted(OPTION_KEYS))}.")
    J = ST.FITJOB
    out = {}
    for k in ("profile", "region", "identifiability"):
        v = opts.get(k, True)
        if not isinstance(v, bool):
            raise JobError(f"options.{k} must be true or false.")
        out[k] = v
    out["level"] = _num(opts, "level", *J["level"], 0.95)
    out["n_sets"] = _num(opts, "n_sets", *J["n_sets"], 200, whole=True)
    out["ident_points"] = _num(opts, "ident_points", *J["ident_points"], 10, whole=True)
    cap = min(max_budget_s or J["max_budget_s"], J["max_budget_s"])
    out["time_budget_s"] = _num(opts, "time_budget_s", J["min_budget_s"], cap, min(J["default_budget_s"], cap))
    return out


def parse_job(doc, max_budget_s=None):
    """Check a job document completely and return (model, dataset, likelihood, settings, options). Every problem becomes a JobError (or the engine's own
    message) that names what to change, so a bad job is refused before any time is spent."""
    if not isinstance(doc, dict):
        raise JobError("The job must be an object.")
    if doc.get("schema") not in (None, SCHEMA):
        raise JobError(f"This job has schema {doc.get('schema')!r}; this program reads {SCHEMA!r}.")
    extra = sorted(set(doc) - {"schema", "model", "data", "spec", "settings", "options"})
    if extra:
        raise JobError(f"Unknown field {extra[0]!r} in the job.")
    for k in ("model", "data", "spec", "settings"):
        if k not in doc:
            raise JobError(f"The job needs '{k}'.")
    try:
        model = repro.model_from_doc(doc["model"])
        ds = FD.Dataset.from_dict(doc["data"])
        ll = FO.Likelihood(model, ds, doc["spec"])
        settings = dict(doc["settings"]) if isinstance(doc["settings"], dict) else doc["settings"]
        opts = clean_options(doc.get("options"), max_budget_s)
        if isinstance(settings, dict):
            settings["time_budget_s"] = opts["time_budget_s"]            # replaced per stage when the job runs; checked here
        OPT.clean_settings(settings, ll)
    except JobError:
        raise
    except ValueError as e:                                                # ModelError, DataError, SpecError, UnitError and FitError are all ValueErrors
        raise JobError(str(e)) from None
    return model, ds, ll, settings, opts


def candidates(model):
    """What a researcher can choose to fit: parameters (value, unit, declared bounds), initial values. Observation parameters come from the specification."""
    info = model.param_info or {}
    params = [dict(key=k, value=float(v), unit=(info.get(k) or {}).get("unit", ""), label=(info.get(k) or {}).get("label", ""),
                   min=(info.get(k) or {}).get("min"), max=(info.get(k) or {}).get("max")) for k, v in model.parameters.items()]
    inits = [dict(key=f"init:{c}", compartment=c, value=float(model.init[c])) for c in model.compartments]
    return dict(parameters=params, initial=inits, time_unit=model.time_unit)


def preview(doc, max_budget_s=None):
    """What the researcher confirms before a fit can run: how the data will be read (plain sentences), the cleaned specification and its hash, notes,
    the number of observations and the quantities that can be fitted. `doc` needs model, data and spec."""
    for k in ("model", "data", "spec"):
        if not isinstance(doc, dict) or k not in doc:
            raise JobError(f"The request needs '{k}'.")
    try:
        model = repro.model_from_doc(doc["model"])
        ds = FD.Dataset.from_dict(doc["data"])
        ll = FO.Likelihood(model, ds, doc["spec"])
    except ValueError as e:
        raise JobError(str(e)) from None
    return dict(reading=ll.reading(), notes=list(ll.notes) + list(ds.notes), n_observations=ll.n_observations, spec=ll.spec, spec_sha256=ll.spec_sha256,
                data_sha256=ds.data_sha256, model_hash=model.hash, time_origin=ds.time[0], candidates=candidates(model),
                budget=dict(default_s=ST.FITJOB["default_budget_s"], min_s=ST.FITJOB["min_budget_s"], max_s=min(max_budget_s or ST.FITJOB["max_budget_s"], ST.FITJOB["max_budget_s"])))


class Progress:
    """Writes progress.json next to the results (atomically) so a server can report where a long job is."""

    def __init__(self, outdir, stages, budget_s):
        self.path = os.path.join(outdir, "progress.json") if outdir else None
        self.stages, self.budget_s, self.t0 = stages, budget_s, time.perf_counter()
        self.done_weight = 0.0

    def update(self, stage, frac=0.0, message=""):
        names = dict(STAGES)
        total = sum(WEIGHT[s] for s in self.stages)
        w = WEIGHT[stage]
        fraction = min(1.0, (self.done_weight + w * max(0.0, min(1.0, frac))) / total)
        rec = dict(stage=stage, stage_label=names[stage], step=self.stages.index(stage) + 1, steps=len(self.stages), fraction=round(fraction, 4), message=message,
                   elapsed_s=round(time.perf_counter() - self.t0, 1), budget_s=self.budget_s)
        if self.path:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(rec, fh)
            os.replace(tmp, self.path)
        return rec

    def finish(self, stage):
        self.done_weight += WEIGHT[stage]


def restore_job(doc, outdir, progress=None):
    """Rebuild the figure, the report and the bundle of a fit from its SAVED record, without fitting again. `doc` holds `model` (the model that was fitted,
    as a model document) and `restore` (the fit record). The record is checked first: its schema and its own hash, that the model is the one that was
    fitted, that the embedded data match their checksum, and that the log-likelihood at the recorded values is the recorded one. A record that fails any
    of these is refused with the reason, never shown. Returns the record."""
    from . import fit_record as FRC, report as R
    rec = doc.get("restore")
    if not isinstance(rec, dict) or "hashes" not in rec or "estimate" not in rec:
        raise JobError("This is not a saved fit record.")
    try:
        model = repro.model_from_doc(doc["model"])
        v = FRC.verify(rec, model)
    except (ValueError, KeyError, TypeError) as e:
        raise JobError(f"The saved fit could not be checked ({e}).") from None
    if v["status"] != "REPRODUCED":
        bad = "; ".join(r["name"] for r in v["rows"] if r["status"] != "pass")
        raise JobError(f"The saved fit does not match this model and its own data, so it is not shown again ({bad}). Fit again.")
    os.makedirs(outdir, exist_ok=True)
    P = Progress(outdir, ["report"], 0)
    if progress:
        progress(P.update("report", 0.0, "Rebuilding the report from the saved fit (no new fit)"))
    R.run(model, outdir, fit=rec)
    P.update("report", 1.0, "Done")
    return rec


def run_job(doc, outdir, max_budget_s=None, progress=None, cancel=None):
    """Run the whole job and write everything into `outdir` (fit_record.json, model_before_fit.json, the report files, results.json, the bundle).
    Returns the fit record. `progress(rec)` is called with each progress record; `cancel()` returning True stops the work (the record then says it was stopped)."""
    if isinstance(doc, dict) and "restore" in doc:
        return restore_job(doc, outdir, progress)
    from . import report as R
    model, ds, ll, settings, opts = parse_job(doc, max_budget_s)
    os.makedirs(outdir, exist_ok=True)
    stages = ["fit"] + [s for s in ("profile", "region", "identifiability") if opts[s]] + ["record", "report"]
    P = Progress(outdir, stages, opts["time_budget_s"])
    t0 = time.perf_counter()
    reserve = min(ST.FITJOB["report_reserve_s"], 0.25 * opts["time_budget_s"])
    shares = ST.FITJOB["shares"]

    def say(stage, frac=0.0, message=""):
        rec = P.update(stage, frac, message)
        if progress:
            progress(rec)

    def budget(stage):
        """This stage's share of the time still free for work: its share of the shares of the stages not yet run."""
        left = opts["time_budget_s"] - reserve - (time.perf_counter() - t0)
        todo = [s for s in stages if s in shares and stages.index(s) >= stages.index(stage)]
        return max(1.0, left * shares[stage] / sum(shares[s] for s in todo))

    say("fit", 0.0, "Starting")
    st = dict(settings, time_budget_s=budget("fit"))
    fit = OPT.fit(ll, st, progress=lambda i, n, best, el: say("fit", i / n, f"start {i} of {n}" + (f", best log-likelihood {best:.2f}" if best is not None else "")), cancel=cancel)
    if fit.best is None:
        raise JobError("The fit did not reach a usable optimum" + (f" ({fit.status})." if fit.status != "complete" else ".") + " Check the bounds and start values, or raise the time budget.")
    P.finish("fit")
    prof = region = ident = None
    if opts["profile"]:
        say("profile", 0.0, "Starting")
        prof = PR.profile(fit, level=opts["level"], time_budget_s=budget("profile"), cancel=cancel,
                          progress=lambda n, total, key, el: say("profile", n / total, f"{n} of {total} quantities, last {key}"))
        if prof.status == "complete":
            prof.r0 = PR.profile_r0(fit, level=opts["level"], time_budget_s=min(300.0, budget("profile")), cancel=cancel)       # R0 is derived, so it is profiled on its own
        P.finish("profile")
    if opts["region"]:
        say("region", 0.0, "Starting")
        region = RG.sample_region(fit, level=opts["level"], n_sets=opts["n_sets"], time_budget_s=budget("region"), cancel=cancel,
                                  progress=lambda n, total, el: say("region", n / total, f"{n} of {total} parameter sets"))
        P.finish("region")
    if opts["identifiability"]:
        say("identifiability", 0.0, "Starting")
        ident = ID.identify_fit(fit, n_points=opts["ident_points"], time_budget_s=budget("identifiability"), cancel=cancel,
                                progress=lambda d: say("identifiability", d["done"] / max(1, d["total"]), f"{d['done']} of {d['total']} points"))
        P.finish("identifiability")
    say("record", 0.0, "Checking and recording")
    rec = FR.build(fit, prof, region, ident)
    P.finish("record")
    say("report", 0.0, "Analysing the model at the fitted values and writing the report")
    R.run(model, outdir, fit=rec)
    P.finish("report")
    say("report", 1.0, "Done")
    return rec
