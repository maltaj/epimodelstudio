"""The "Fitting to data" part of the report (fitting, step 8b): the model at the fitted values, and the section built from a fit record.

The analysis of a fitted model is the ordinary analysis of the model with the fitted parameters and initial values put in. The labels
DERIVED / CHECKED NUMERICALLY / NOT DECIDED then hold AT THE FITTED VALUES; they say nothing about other values, and the fitted values
themselves carry ESTIMATED (or NOT DECIDED when a cross-check of the fit failed). Nothing here changes a report made without a fit.
"""
import html as _html
import os

from . import fit_record as FR
from .fit_opt import FitError

SOURCE_TEXT = "fitted (ESTIMATED)"
GLOSSARY_IDS = ["estimated", "profile_interval", "fit_band", "identifiability"]       # terms added to the glossary section of a report made with a fit

NOTE = ("Values marked `[ESTIMATED]` were fitted to data (section \"Fitting to data\"). The labels `[DERIVED]`, `[CHECKED NUMERICALLY]` and `[NOT DECIDED]` "
        "in this report hold at the fitted values only; they say nothing about other values.")


def _md(s):
    return _html.escape(str(s), quote=False).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def apply_estimate(model, rec):
    """A copy of `model` (the model that was fitted: its hash must match the record) with the fitted parameters and initial values put in,
    and the source of each fitted parameter set to 'fitted (ESTIMATED)'. Returns the new Model."""
    from .repro import model_to_dict, model_from_dict
    if model.hash != rec["hashes"]["model"]:
        raise FitError("This is not the model that was fitted: its hash differs from the one in the fit record.")
    d = model_to_dict(model)
    est = rec["estimate"]
    for k, v in est.items():
        if k in d["parameters"]:
            old = d["parameters"][k]
            info = (model.param_info or {}).get(k) or {}
            entry = {"value": float(v), "source": SOURCE_TEXT}
            for key in ("unit", "label", "min", "max"):
                if info.get(key) is not None:
                    entry[key] = info[key]
            d["parameters"][k] = entry
        elif k.startswith("init:") and k.split(":", 1)[1] in d["init"]:
            d["init"][k.split(":", 1)[1]] = float(v)
    return model_from_dict(d)


def _cap(t):
    return t[:1].upper() + t[1:]


def _fmt(v):
    return "–" if v is None else f"{v:.4g}"


def interval_rows(rec):
    """(quantity, estimate, interval text, status text) for the table."""
    rows = []
    lvl = rec.get("level")
    for k, v in rec["estimate"].items():
        iv = (rec.get("intervals") or {}).get(k)
        if iv is None:
            rows.append((k, _fmt(v), "not computed", ""))
            continue
        lo = f"{_fmt(iv['lower'])}" + (" (open)" if iv["lower_open"] else "")
        hi = f"{_fmt(iv['upper'])}" + (" (open)" if iv["upper_open"] else "")
        stat = "not determined by these data" if iv["lower_open"] or iv["upper_open"] else "found"
        rows.append((k, _fmt(v), f"{lo} to {hi}", stat))
    r0 = r0_profile(rec)
    if r0 is not None:
        lo = f"{_fmt(r0['lower'])}" + (" (open)" if r0["lower_open"] else "")
        hi = f"{_fmt(r0['upper'])}" + (" (open)" if r0["upper_open"] else "")
        rows.append(("R0 (derived)", _fmt(r0["estimate"]), f"{lo} to {hi}", "not determined by these data" if r0["lower_open"] or r0["upper_open"] else "found"))
    return rows


def rate_lines(rec):
    """One sentence per fitted rate, stated per day (and per the model's own time unit when that is not the day), with the interval where one was
    found and, for a per-person leaving rate, the mean time in the compartment in days."""
    lvl = rec.get("level")
    out = []
    for r in rec.get("rates") or []:
        s = f"{r['key']} = {_fmt(r['per_day'])} per day"
        if r["model_time_unit"] != "day":
            s += f" ({_fmt(r['estimate'])} per {r['model_time_unit']}, the model's own unit)"
        if r.get("lower_per_day") is not None:
            s += f", {lvl * 100:g} % interval {_fmt(r['lower_per_day'])} to {_fmt(r['upper_per_day'])}"
        elif r.get("interval_open"):
            s += ", interval not determined by these data on at least one side"
        if r.get("mean_days") is not None:
            s += f"; mean time before leaving {r['leaves']} by this route {_fmt(r['mean_days'])} days"
            if r.get("mean_days_lower") is not None:
                s += f" ({_fmt(r['mean_days_lower'])} to {_fmt(r['mean_days_upper'])})"
        out.append(s + ".")
    return out


def r0_profile(rec):
    """The finished profile interval for R0 in the record, or None."""
    r0 = (rec.get("profile") or {}).get("r0")
    return r0 if r0 and r0.get("available") and r0.get("complete") else None


def plain_statement(rec):
    """One short paragraph for the Overview."""
    n = rec["n_observations"]
    first = rec["sentences"][0] if rec["sentences"] else ""
    more = f" ({len(rec['estimate']) - 1} more fitted quantities are in the Fitting section)" if len(rec["estimate"]) > 1 else ""
    if rec["label"] != FR.ESTIMATED:
        return (f"**Fitting to data.** The model was fitted to {n} observations, but the fit is `[NOT DECIDED]`: " + "; ".join(_md(r) for r in rec["label_reasons"]) +
                ". Do not rely on the fitted values.\n")
    return f"**Fitting to data.** Some values were fitted to {n} observations. {_md(first)}{more} A fit shows how well the model matches these data, not that the model is true.\n"


def figure(model, rec, outdir, name="fit.png"):
    """Draw the data, the expected curve at the estimate and, if the record has one, the band. `model` is the model that was fitted. Returns the
    file name, or None when the model cannot be simulated."""
    import os
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from . import fit_data as FD, fit_obs as FO
    ds = FD.Dataset.from_dict(rec["data"])
    ll = FO.Likelihood(model, ds, rec["spec"])
    c = ll.curve(rec["estimate"], n=160)
    if c is None:
        return None
    band = ((rec.get("region") or {}).get("bands") or {}).get("series", {})
    names = list(c["series"])
    fig, axes = plt.subplots(len(names), 1, figsize=(7, 3.2 * len(names)), squeeze=False)
    for ax, nm in zip(axes[:, 0], names):
        s = next(x for x in ll._series if x["spec"]["name"] == nm)
        a = s["active"]
        if nm in band:
            b = band[nm]
            if "predictive_lower" in b:
                ax.fill_between(band_times(rec), b["predictive_lower"], b["predictive_upper"], color="#d5e1f2", alpha=0.7, lw=0, label="where new data could fall")
            ax.fill_between(band_times(rec), b["lower"], b["upper"], color="#9bb7e0", alpha=0.6, lw=0, label="band for the expected value")
        ax.plot(c["times"], c["series"][nm], color="#1f4e99", lw=2, label="expected curve at the estimate")
        ax.plot(np.asarray(ll.t, dtype=float)[: len(a)][a], np.asarray(s["y"])[a], "o", color="#222", ms=4, label="data")
        ax.set_xlabel(f"time since the first data date ({model.time_unit})"); ax.set_ylabel(nm); ax.grid(alpha=.3); ax.legend(fontsize=8)
    fig.suptitle("Data and fitted expected curve (ESTIMATED)", fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(outdir, name), dpi=140)
    plt.close(fig)
    return name


def band_times(rec):
    return rec["region"]["bands"]["times"]


def section_markdown(rec, badge, fig=None):
    """The full section as a list of markdown blocks. `fig` is the file name of the figure from `figure`, if one was drawn."""
    n, lvl = rec["n_observations"], rec.get("level")
    out = [f"\n## Fitting to data {badge(rec['label'])}\n", _md(rec["statement"]) + "\n"]
    if rec["label"] != FR.ESTIMATED:
        out.append("**The fit is not decided.** " + "; ".join(_md(r) for r in rec["label_reasons"]) + ". Treat the numbers below as unchecked.\n")
    out.append("### How the data were read\n")
    out += [f"- {_md(x['text'])}" for x in rec["reading"]]
    out.append(f"\nThere are {n} observations used. The data file's checksum and the data as read are in the fit record (`fit_record.json` in the bundle).\n")
    if fig:
        out.append(f"![Data and fitted curve]({fig})\n")
        out.append("*Points: the data. Line: the model's expected value at the estimate. Shaded band (if shown): lowest and highest expected value over parameter sets "
                   "inside the joint likelihood region; it is not a prediction interval, so many data points can lie outside it. A lighter band behind it (if shown) is where new data "
                   "like these could fall, from the parameter sets and the observation noise; it is approximate, with no guaranteed coverage.*\n")
    out.append("### Estimates\n")
    out.append(f"| Quantity | Estimate | {f'{lvl * 100:g} % interval' if lvl else 'Interval'} | Status |\n|---|---|---|---|")
    out += [f"| {_md(a)} | {b} | {c} | {_md(d)} |" for a, b, c, d in interval_rows(rec)]
    out.append("")
    out += [f"- {_md(s)}" for s in rec["sentences"]]
    rl = rate_lines(rec)
    if rl:
        out.append("\n### Fitted rates per day\n")
        out += [f"- {_md(x)}" for x in rl]
    reg = rec.get("region")
    if reg:
        out.append("\n### Uncertainty band and R0\n")
        out.append(_md(reg["description"]) + "\n")
        r0 = reg.get("r0")
        if r0 and r0.get("available"):
            out.append(f"R0 at the estimate is {_fmt(r0['estimate'])}; over {r0['n_sets']} sets (the estimate and the sampled sets) it ranges from {_fmt(r0['lower'])} to {_fmt(r0['upper'])} "
                       f"({_fmt(100 * r0['fraction_above_one'])} % of the sets above 1). {_md(r0['note'][:1].upper() + r0['note'][1:])}. " + ("The profile interval for R0 is in the Estimates table." if r0_profile(rec) else "Sampled, not a profile interval.") + "\n")
        elif r0:
            out.append("R0 over the sampled sets is not available: " + _md(r0.get("reason", "")) + "\n")
    ident = rec.get("identifiability")
    if ident:
        out.append("### Can these data tell the quantities apart?\n")
        out.append(f"{badge(ident['label'])} " + _md(_cap(ident["description"].split(": ", 1)[1] if ": " in ident["description"] else ident["description"])) + "\n")
    cmp_ = rec.get("comparison")
    if cmp_:
        out.append("### Model comparison\n")
        out.append(_md(str(cmp_.get("note", ""))) + "\n")
    out.append("### Checks on the fit\n")
    fails = [c for c in rec["checks"] if c["status"] == "FAIL"]
    out.append(f"{len(rec['checks']) - len(fails)} of {len(rec['checks'])} checks passed.\n")
    for c in rec["checks"]:
        mark = "✔" if c["status"] == "pass" else "✘ FAILED"
        out.append(f"- {mark} ({_md(c['source'])}) {_md(c['name'])}" + (f": {_md(c['detail'])}" if c["detail"] else ""))
    out.append("\n### What these numbers do not say\n")
    out += [f"- {_md(x)}" for x in rec["limitations"]]
    h = rec["hashes"]
    out.append("\n### Record\n")
    out.append(f"Model as fitted (SHA-256): `{h['model']}`. Data as read: `{h['data']}`. Specification: `{h['spec']}`. Fit settings: `{h['settings']}`. "
               f"Fit record: `{rec['fit_record_sha256']}`. The analysis above uses the model with the fitted values put in, so its model hash differs from the first one.\n")
    return out


_TEX_CHARS = {"–": "--", "—": "---", "‘": "`", "’": "'", "“": "``", "”": "''", "…": "\\ldots{}", "≤": "$\\le$", "≥": "$\\ge$", "≈": "$\\approx$",
              "×": "$\\times$", "·": "$\\cdot$", "±": "$\\pm$", "→": "$\\to$", "✔": "pass", "✘": "FAILED", "−": "$-$", "°": "$^\\circ$", "\u00a0": "~"}


def tex_text(s):
    """Plain text made safe for LaTeX: every special character escaped, and the few non-ASCII characters this section uses written in LaTeX."""
    from .latex import esc
    out = esc(str(s).replace("**", "").replace("`", ""))
    for k, v in _TEX_CHARS.items():
        out = out.replace(k, v)
    return out


def section_tex(rec, tag, fig=None):
    """The same section as `section_markdown`, as LaTeX (a string). `tag` writes a label, as in latex.tag."""
    t = tex_text
    n, lvl = rec["n_observations"], rec.get("level")
    o = [r"\section{Fitting to data} " + tag(rec["label"]), t(rec["statement"]) + "\n"]
    if rec["label"] != FR.ESTIMATED:
        o.append(r"\textbf{The fit is not decided.} " + "; ".join(t(x) for x in rec["label_reasons"]) + ". Treat the numbers below as unchecked.\n")
    o.append(r"\subsection*{How the data were read}")
    o.append(r"\begin{itemize}" + "".join(r"\item " + t(x["text"]) for x in rec["reading"]) + r"\end{itemize}")
    o.append(f"There are {n} observations used. The data as read are in the fit record (\\texttt{{fit\\_record.json}} in the bundle).\n")
    if fig:
        o.append(r"\begin{figure}[H]\centering\includegraphics[width=.8\linewidth]{" + os.path.basename(fig) + r"}\caption{Data and fitted curve. Points: the data. Line: the model's "
                 "expected value at the estimate. Shaded band (if shown): lowest and highest expected value over parameter sets inside the joint likelihood region; it is not a "
                 "prediction interval, so many data points can lie outside it. A lighter band behind it (if shown) is where new data like these could fall, from the parameter sets and the "
                 "observation noise; it is approximate, with no guaranteed coverage.}\\end{figure}")
    o.append(r"\subsection*{Estimates}")
    head = f"{lvl * 100:g}\\% interval" if lvl else "Interval"
    o.append(r"\begin{table}[H]\centering\small\begin{tabular}{@{}llll@{}}\toprule Quantity & Estimate & " + head + r" & Status\\\midrule " +
             r"\\ ".join(" & ".join(t(x) for x in row) for row in interval_rows(rec)) + r"\\\bottomrule\end{tabular}\end{table}")
    o.append(r"\begin{itemize}" + "".join(r"\item " + t(x) for x in rec["sentences"]) + r"\end{itemize}")
    rl = rate_lines(rec)
    if rl:
        o.append(r"\subsection*{Fitted rates per day}")
        o.append(r"\begin{itemize}" + "".join(r"\item " + t(x) for x in rl) + r"\end{itemize}")
    reg = rec.get("region")
    if reg:
        o.append(r"\subsection*{Uncertainty band and $R_0$}")
        o.append(t(reg["description"]))
        r0 = reg.get("r0")
        if r0 and r0.get("available"):
            o.append(t(f"R0 at the estimate is {_fmt(r0['estimate'])}; over {r0['n_sets']} sets (the estimate and the sampled sets) it ranges from {_fmt(r0['lower'])} to "
                       f"{_fmt(r0['upper'])} ({_fmt(100 * r0['fraction_above_one'])} % of the sets above 1). {r0['note'][:1].upper() + r0['note'][1:]}. " + ("The profile interval for R0 is in the Estimates table." if r0_profile(rec) else "Sampled, not a profile interval.")))
        elif r0:
            o.append(t("R0 over the sampled sets is not available: " + str(r0.get("reason", ""))))
    ident = rec.get("identifiability")
    if ident:
        o.append(r"\subsection*{Can these data tell the quantities apart?}")
        o.append(tag(ident["label"]) + " " + t(_cap(ident["description"].split(": ", 1)[1] if ": " in ident["description"] else ident["description"])))
    cmp_ = rec.get("comparison")
    if cmp_:
        o.append(r"\subsection*{Model comparison}")
        o.append(t(str(cmp_.get("note", ""))))
    fails = [c for c in rec["checks"] if c["status"] == "FAIL"]
    o.append(r"\subsection*{Checks on the fit}")
    o.append(f"{len(rec['checks']) - len(fails)} of {len(rec['checks'])} checks passed.")
    o.append(r"\begin{itemize}\small" + "".join(
        r"\item " + (r"\textbf{FAILED} " if c["status"] != "pass" else r"\textbf{pass} ") + f"({t(c['source'])}) " + t(c["name"]) + (": " + t(c["detail"]) if c["detail"] else "")
        for c in rec["checks"]) + r"\end{itemize}")
    o.append(r"\subsection*{What these numbers do not say}")
    o.append(r"\begin{itemize}" + "".join(r"\item " + t(x) for x in rec["limitations"]) + r"\end{itemize}")
    h = rec["hashes"]
    o.append(r"\subsection*{Record}")
    o.append("\\begin{itemize}\\footnotesize " + "".join(
        r"\item " + k + r": \texttt{" + v[:32] + r"}\newline\texttt{" + v[32:] + "}" for k, v in
        (("Model as fitted (SHA-256)", h["model"]), ("Data as read", h["data"]), ("Specification", h["spec"]), ("Fit settings", h["settings"]), ("Fit record", rec["fit_record_sha256"]))) + r"\end{itemize}")
    o.append("The analysis in this report uses the model with the fitted values put in, so its model hash differs from the first one.")
    return "\n\n".join(o)
