"""How to cite an analysis, and a methods paragraph a researcher can paste into a paper.

Everything is written from the run record (engine version, model hash, settings, software versions), so the text states what was
actually used. Nothing here invents an author, a DOI or a publication: the citation names the tool, its version and the exact model.
"""
import re
from . import settings as ST

REFS = [
    "Diekmann O, Heesterbeek JAP, Metz JAJ. On the definition and the computation of the basic reproduction ratio R0 in models for "
    "infectious diseases in heterogeneous populations. J Math Biol. 1990;28:365-382.",
    "van den Driessche P, Watmough J. Reproduction numbers and sub-threshold endemic equilibria for compartmental models of disease "
    "transmission. Math Biosci. 2002;180:29-48.",
]


def _year(rec):
    return rec["created_utc"][:4]


def _date(rec):
    return rec["created_utc"][:10]


def _bib(s):
    """Text safe inside a BibTeX braced field."""
    return re.sub(r"([{}%&#_$^~\\])", lambda mo: "" if mo.group(1) in "{}\\" else "\\" + mo.group(1), str(s))


def citation(m, rec):
    """One-line text citation for the tool and this exact model."""
    h = rec["model"]["hash_sha256"]
    return (f"Epidemic Model Studio (epimodelstudio), version {rec['engine']['version']}. Analysis of the model \"{m.name}\" "
            f"(model hash SHA-256 {h[:16]}...), created {_date(rec)} (UTC).")


def bibtex(m, rec):
    h = rec["model"]["hash_sha256"]
    key = f"epimodelstudio{_year(rec)}_{h[:8]}"
    return ("@misc{" + key + ",\n"
            "  title  = {Epidemic Model Studio (epimodelstudio)},\n"
            f"  year   = {{{_year(rec)}}},\n"
            f"  note   = {{Software version {_bib(rec['engine']['version'])}. Analysis of the model \"{_bib(m.name)}\", "
            f"model hash (SHA-256) {h}, created {_date(rec)} (UTC)}}\n"
            "}")


_NOISE = {"poisson": "Poisson", "negbin": "negative binomial", "gaussian": "Gaussian", "normal": "Gaussian"}


def fit_methods(fit):
    """A methods paragraph for a fit, built only from what the fit record says was done (no actor)."""
    spec, st, est = fit["spec"], fit["settings"], fit["estimate"]
    series = spec.get("series", [])
    names = ", ".join(x["name"] for x in series) or "the data"
    noise = sorted({_NOISE.get(x.get("noise"), str(x.get("noise"))) for x in series})
    fitted = [k for k in est]
    lvl = fit.get("level") or 0.95
    t = (f"The model was fitted to {fit['n_observations']} observations ({names}). Each series was linked to the model through an observation model with "
         f"{' and '.join(noise)} noise and a reporting fraction. Quantities fitted: {', '.join(fitted)}. They were estimated by maximum likelihood, searching on "
         f"log or logit scales from {st.get('n_starts', 'several')} Latin hypercube starting points (seed {st.get('seed')}) with the Nelder-Mead method. "
         f"Intervals are {lvl * 100:g} % profile-likelihood intervals (Raue et al., 2009), one quantity at a time, using a chi-square approximation; a side that the data "
         "do not bound is reported as not determined. ")
    reg = fit.get("region")
    if reg and reg.get("n_sets"):
        t += (f"The uncertainty band and the range of R0 are the lowest and highest values over {reg['n_sets']} parameter sets sampled by hit-and-run "
              f"from the joint {lvl * 100:g} % likelihood region; the band is not a prediction interval for the data. ")
    if fit.get("identifiability"):
        t += "A local sensitivity test was used to look for combinations of fitted quantities that the data cannot separate; it is not a proof of structural identifiability. "
    n = len(fit["checks"]); bad = sum(1 for c in fit["checks"] if c["status"] == "FAIL")
    t += (f"The fit is labelled {fit['label']} ({n - bad} of {n} checks on the fit passed). Reporting delays and seasonality were not modelled, and a fit shows how well "
          f"the model matches these data, not that the model is correct. The data are identified by the SHA-256 hash {fit['hashes']['data'][:16]}... and the fit record by "
          f"{fit['fit_record_sha256'][:16]}...; both are in the reproducibility bundle (fit_record.json).")
    return t


def methods_paragraph(m, rec, fit=None):
    """A neutral methods paragraph (no actor), built only from what the run record says was used."""
    st, e = rec["settings"], rec["environment"]
    sim, ver = st["simulation"], st["verification"]
    infected = len(m.infected)
    units = ""
    if m.time_unit != "unspecified":
        units = f" Time is measured in {m.time_unit}" + (f" and population in {m.pop_unit}" if m.pop_unit != "unspecified" else "") + "."
    return (
        f"The model \"{m.name}\" is a deterministic compartmental system of ordinary differential equations with {len(m.compartments)} compartments, "
        f"{len(m.flows)} flows and {len(m.parameters)} parameters ({infected} infected {'compartment' if infected == 1 else 'compartments'}).{units} "
        "The equations were derived symbolically from the flow definitions. The basic reproduction number R0 was computed at the disease-free "
        "equilibrium as the spectral radius of the next-generation matrix (Diekmann et al., 1990; van den Driessche and Watmough, 2002), and "
        "local stability was assessed from the eigenvalues of the Jacobian matrix. Each result carries one of three labels: DERIVED (derived "
        "symbolically), CHECKED NUMERICALLY (established by numerical computation only) or NOT DECIDED. "
        f"Simulations used the {sim['method']} integrator in SciPy (relative tolerance {sim['rtol']:g}, absolute tolerance {sim['atol']:g}). "
        f"Symbolic results were re-evaluated numerically at {ver['n_param_sets']} random parameter sets around the given values, and simulations were "
        "repeated with independent integrators; a failed check downgrades the label of the result it covers. "
        f"The analysis ran on epimodelstudio {rec['engine']['version']} (Python {e['python']}, NumPy {e['numpy']}, SciPy {e['scipy']}, SymPy {e['sympy']}). "
        f"The exact model is identified by its SHA-256 hash {rec['model']['hash_sha256'][:16]}... and the analysis can be repeated from the "
        "reproducibility bundle with the command `python -m epimodelstudio reproduce` followed by the path of the unzipped folder."
        + (" " + fit_methods(fit) + " The analysis above was made at the fitted values." if fit else "")
    )


RAUE_REF = ("Raue A, Kreutz C, Maiwald T, Bachmann J, Schilling M, Klingmüller U, Timmer J. Structural and practical identifiability analysis of partially "
            "observed dynamical models by exploiting the profile likelihood. Bioinformatics. 2009;25(15):1923-1929.")


def how_to_cite_text(m, rec, fit=None):
    """The content of how_to_cite.txt."""
    return "\n".join([
        "HOW TO CITE THIS ANALYSIS", "=" * 25, "",
        "Text citation", "-------------", citation(m, rec), "",
        "BibTeX", "------", bibtex(m, rec), "",
        "The citation names the tool, its version and the exact model. It does not name an author or a publication; add those if your",
        "journal or institution requires them.", "",
        "Methods paragraph (edit to fit the paper)", "-----------------------------------------",
        methods_paragraph(m, rec, fit).replace("`", ""), "",
        "References for the methods paragraph", "------------------------------------",
        *REFS, *([RAUE_REF] if fit else []), "",
    ])
