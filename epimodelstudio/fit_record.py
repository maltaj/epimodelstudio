"""The fit record (fitting, step 8a): everything about one fit in one plain-data dictionary, with one hash, plain-words statements and a re-check.

A record holds the data (embedded, so the record stands alone), the observation specification, the fit settings, the fitted values with
their intervals, the bands and R0 range if they were computed, the identifiability check, every cross-check row from every stage, the
limitations that go with the numbers, and four hashes (model, data, specification, settings) plus one hash over what was fitted and what
came out. `verify` rebuilds the likelihood from the record and the model and says whether the stored values reproduce; with `refit=True`
it also repeats the fit with the stored settings and seed.

Trust label. Fitted values carry ESTIMATED: values chosen to make the model match these data under the stated observation model. It says how
well the model matches, not that the model is true. If any cross-check of the fit, the profile, the region sampler or the identifiability
test failed, or the fit was stopped before it finished, the label becomes NOT DECIDED and the reason is given, the same rule as in the rest
of the tool.
"""
import hashlib
import json
import math

import numpy as np

from . import fit_data as FD, fit_obs as FO, fit_opt as OPT
from .fit_opt import FitError
from .settings import ENGINE_VERSION

SCHEMA = "epimodelstudio-fit-record/1"
ESTIMATED, NOT_DECIDED = "ESTIMATED", "NOT DECIDED"
STATEMENT = ("ESTIMATED: values chosen to make the model match these data under the stated observation model. This says how well the model "
             "matches these data, not that the model is true, and it does not extend to data collected another way.")


def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, np.ndarray):
        return _clean(x.tolist())
    if isinstance(x, (float, np.floating)):
        return None if not math.isfinite(float(x)) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def settings_from(fit):
    """The settings dict that repeats this fit (the same bounds, starts, scales, numbers of starts, seed and budget)."""
    parameters, initial = {}, {}
    for f in fit.frees:
        e = dict(min=f.lo, max=f.hi, start=f.start, scale=f.scale)
        if f.kind == "parameter":
            parameters[f.key] = e
        elif f.kind == "initial":
            initial[f.key.split(":", 1)[1]] = e
    o = fit.opts
    return dict(parameters=parameters, initial=initial, n_starts=o["n_starts"], seed=o["seed"], time_budget_s=o["time_budget_s"],
                max_evaluations=o["max_evaluations"])


def _round(v):
    return float(f"{float(v):.8g}")


def record_sha256(rec):
    """Hash over what was fitted and what came out: the four hashes, the estimate and the log-likelihood to 8 significant digits."""
    h = rec["hashes"]
    body = dict(model=h["model"], data=h["data"], spec=h["spec"], settings=h["settings"], n_observations=rec["n_observations"],
                loglik=_round(rec["loglik"]), estimate={k: _round(v) for k, v in sorted(rec["estimate"].items())})
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _row(source, key, name, ok, detail):
    return dict(source=source, key=key, name=name, status="pass" if ok else "FAIL", detail=detail)


def rates_per_day(model, estimate, intervals):
    """Each fitted model parameter whose declared unit has time to the power -1 (a rate: 1/day, 1/(person*day), 1/week ...), stated per day. Rows have the
    value per model time unit and per day (estimate, and the interval ends where one was found) and, for a rate that is only a per-person leaving rate of one compartment (a flow written rate*X out of X), the mean time 1/rate in days:
    1/gamma is the mean infectious period for a recovery rate. A rate such as a transmission rate gets no mean time. The interval of a mean time is the reciprocal of the interval of the rate.
    Nothing is returned when the model has no declared time unit or the parameter no declared unit."""
    from .units import parse_unit, TIME_UNITS, UnitError
    if model.time_unit not in TIME_UNITS:
        return []
    per_day = TIME_UNITS["day"] / TIME_UNITS[model.time_unit]                      # model-unit rate -> rate per day
    out = []
    for k, est in estimate.items():
        unit = (model.param_info.get(k) or {}).get("unit")
        if k not in model.parameters or not unit:
            continue
        try:
            t_exp, p_exp, _ = parse_unit(unit, model.time_unit)
        except UnitError:
            continue
        if t_exp != -1:
            continue
        iv = intervals.get(k) or {}
        found = iv and not (iv.get("lower_open") or iv.get("upper_open"))
        row = dict(key=k, unit=unit, model_time_unit=model.time_unit, estimate=est, per_day=est * per_day,
                   lower_per_day=iv["lower"] * per_day if found else None, upper_per_day=iv["upper"] * per_day if found else None,
                   interval_open=bool(iv) and not found, has_interval=bool(iv))
        leaves = [f.src for f in model.flows if f.src and "".join(str(f.rate).split()) in (f"{k}*{f.src}", f"{f.src}*{k}")]
        if p_exp == 0 and est > 0 and len(leaves) == 1:
            row.update(leaves=leaves[0], mean_days=1.0 / (est * per_day), mean_days_lower=1.0 / (iv["upper"] * per_day) if found and iv["upper"] > 0 else None,
                       mean_days_upper=1.0 / (iv["lower"] * per_day) if found and iv["lower"] > 0 else None)
        out.append(row)
    return out


def _limitations(n, profile, region, ident):
    out = [f"The intervals come from the profile likelihood with a chi-square approximation, one quantity at a time, from {n} observation{'' if n == 1 else 's'}. "
           "With few observations they can be somewhat too narrow; in the tool's own simulations about 91 to 99 % of intervals held the true value when 95 % was asked for.",
           "A fit says how well the model matches these data; it does not show that the model is correct or that the data are complete. Reporting delays and seasonality are not modelled."]
    if region is not None:
        out.append("The band is the lowest and highest EXPECTED curve over parameter sets inside the joint likelihood region; it is not a prediction interval for the "
                   f"data, and because the sets are sampled ({region.n_sets} of them) it is an inner estimate that can be somewhat narrow.")
        r0p = getattr(profile, "r0", None) if profile is not None else None
        if r0p and r0p.get("available") and r0p.get("complete"):
            out.append("The R0 range is taken over the same sampled sets and is only a range; the profile interval for R0 (R0 held fixed, the other quantities re-fitted; "
                       "chi-square approximation) is the one to quote.")
        else:
            out.append("The R0 range is taken over the same sampled sets; it is not a profile interval for R0.")
        out.append("The lighter band is approximate: it adds observation noise to expected curves at parameter sets drawn uniformly from the likelihood region, "
                   "so it has no guaranteed coverage.")
    if ident is not None:
        out.append(ident.statement + " A clean result does not mean narrow intervals: read the interval widths.")
    return out


def _stopped_notes(stopped, region):
    """A stage after the fit that was stopped (time budget or cancel) leaves the estimate valid but its extras incomplete: say so in the record."""
    out = []
    if "profile" in stopped:
        out.append("The interval calculation was stopped before it finished (time budget or cancel), so some or all intervals are missing. An estimate without an interval "
                   "says nothing about how well the data determine it.")
    if "region" in stopped:
        out.append(f"The sampling of the likelihood region was stopped before it finished, so the band and the R0 range use only the {region.n_sets if region is not None else 0} sets drawn.")
    if "identifiability" in stopped:
        out.append("The identifiability test was stopped before it finished; its result is incomplete.")
    return out


def _sentences(estimate, intervals, level, n):
    out = []
    pc = f"{level * 100:g} %" if level else ""
    for k, v in estimate.items():
        iv = intervals.get(k)
        if iv is None:
            out.append(f"{k} is ESTIMATED at {v:.4g} (no interval was computed).")
        elif iv["lower_open"] or iv["upper_open"]:
            side = "both sides" if iv["lower_open"] and iv["upper_open"] else ("the lower side" if iv["lower_open"] else "the upper side")
            out.append(f"{k} is ESTIMATED at {v:.4g}, but these data do not determine it: the {pc} interval stays open on {side} (it reaches the bound "
                       f"{iv['lower'] if iv['lower_open'] else iv['upper']:.4g}).")
        else:
            out.append(f"{k} is ESTIMATED at {v:.4g} ({pc} interval {iv['lower']:.4g} to {iv['upper']:.4g}; profile likelihood, approximate, from {n} observations).")
    return out


def build(fit, profile=None, region=None, ident=None, compare=None, bands=True, r0=True):
    """Assemble the record of a fit from a FitResult and, optionally, its ProfileResult, RegionSample, IdentResult and a comparison table."""
    if fit.best is None:
        raise FitError("There is no fitted optimum to record.")
    ll = fit.likelihood
    data = ll.data.to_dict()
    n = ll.n_observations
    estimate = {k: float(v) for k, v in fit.theta.items()}
    intervals = {r["key"]: r for r in (profile.intervals if profile is not None else [])}
    level = profile.level if profile is not None else None
    hashes = dict(model=ll.model.hash, data=ll.data.data_sha256, source_file=ll.data.source_sha256, spec=ll.spec_sha256, settings=fit.settings_sha256)
    checks = [dict(_row("fit", c["key"], c["name"], c["status"] == "pass", c["detail"])) for c in fit.checks]
    for src, part in (("profile", profile), ("region", region)):
        if part is not None:
            checks += [_row(src, c["key"], c["name"], c["status"] == "pass", c["detail"]) for c in part.checks]
    if ident is not None:
        checks += [_row("identifiability", c["key"], c["name"], c["status"] == "pass", c["detail"]) for c in ident.checks]
    again = FD.Dataset.from_dict(json.loads(json.dumps(data)))
    checks.append(_row("record", "data_hash", "The embedded data record gives the recorded data hash when it is read back",
                       again.data_sha256 == hashes["data"], again.data_sha256[:16] + "…"))
    inside = all(f.lo <= estimate[f.key] <= f.hi for f in fit.frees)
    checks.append(_row("record", "inside_bounds", "Every fitted value lies inside its bounds", inside, ""))
    failed = [c for c in checks if c["status"] == "FAIL"]
    stopped = [name for name, part in (("fit", fit), ("profile", profile), ("region", region), ("identifiability", ident))
               if part is not None and getattr(part, "status", "complete") != "complete"]
    reasons = [f"check failed: {c['name']}" for c in failed] + ([f"stopped before finishing: {', '.join(stopped)}"] if "fit" in stopped else [])
    label = ESTIMATED if not reasons else NOT_DECIDED
    rec = dict(
        schema=SCHEMA, engine_version=ENGINE_VERSION, label=label, label_reasons=reasons, statement=STATEMENT,
        model=dict(name=ll.model.name, hash=hashes["model"], time_unit=ll.model.time_unit),
        n_observations=n, loglik=float(fit.loglik), estimate=estimate, hashes=hashes,
        data=data, spec=ll.spec, settings=_clean(settings_from(fit)), reading=ll.reading(),
        fit=fit.to_dict(), profile=profile.to_dict() if profile is not None else None,
        region=region.to_dict(bands=bands, r0=r0) if region is not None else None,
        identifiability=ident.to_dict() if ident is not None else None, comparison=_clean(compare) if compare is not None else None,
        intervals=_clean({k: {f: v[f] for f in ("estimate", "lower", "upper", "lower_status", "upper_status", "lower_open", "upper_open")} for k, v in intervals.items()}),
        rates=rates_per_day(ll.model, estimate, intervals), level=level, sentences=_sentences(estimate, intervals, level, n) if level else _sentences(estimate, {}, None, n),
        limitations=_limitations(n, profile, region, ident) + _stopped_notes(stopped, region), checks=checks)
    rec = _clean(rec)
    rec["fit_record_sha256"] = record_sha256(rec)
    return rec


def verify(rec, model, refit=False, rel=1e-8):
    """Rebuild the likelihood from the record and `model`, and say whether the stored values reproduce. Returns dict(status, rows) with status
    REPRODUCED or DIFFERS. `refit=True` also repeats the fit with the stored settings and seed (can take as long as the original fit)."""
    rows = []
    def add(key, name, ok, detail=""):
        rows.append(_row("verify", key, name, ok, detail))
    add("schema", "The record has the expected schema", rec.get("schema") == SCHEMA, str(rec.get("schema")))
    add("record_hash", "The record's own hash matches its contents", record_sha256(rec) == rec.get("fit_record_sha256"), "")
    add("model_hash", "The model given is the one that was fitted", model.hash == rec["hashes"]["model"], f"{model.hash[:12]}… against {rec['hashes']['model'][:12]}…")
    if rows[-1]["status"] == "FAIL" or rows[1]["status"] == "FAIL" or rows[0]["status"] == "FAIL":
        return dict(status="DIFFERS", rows=rows)
    try:
        ds = FD.Dataset.from_dict(rec["data"])
    except FD.DataError as e:
        add("data", "The embedded data record is intact", False, str(e))
        return dict(status="DIFFERS", rows=rows)
    add("data", "The embedded data record is intact", ds.data_sha256 == rec["hashes"]["data"], "")
    ll = FO.Likelihood(model, ds, rec["spec"])
    add("spec_hash", "The specification gives the recorded hash", ll.spec_sha256 == rec["hashes"]["spec"], "")
    val = ll(rec["estimate"])
    add("loglik", "The log-likelihood at the recorded values equals the recorded one", math.isfinite(val) and abs(val - rec["loglik"]) <= rel * max(1.0, abs(rec["loglik"])),
        f"{val:.9f} against {rec['loglik']:.9f}")
    if refit:
        fit = OPT.fit(ll, rec["settings"])
        add("settings_hash", "The stored settings give the recorded settings hash", fit.settings_sha256 == rec["hashes"]["settings"], "")
        add("refit", "A new fit with the stored settings and seed reaches the recorded log-likelihood",
            fit.best is not None and abs(fit.loglik - rec["loglik"]) <= 1e-6 * max(1.0, abs(rec["loglik"])), f"{fit.loglik:.9f} against {rec['loglik']:.9f}" if fit.best else "no optimum")
    return dict(status="REPRODUCED" if all(r["status"] == "pass" for r in rows) else "DIFFERS", rows=rows)
