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


def methods_paragraph(m, rec):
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
    )


def how_to_cite_text(m, rec):
    """The content of how_to_cite.txt."""
    return "\n".join([
        "HOW TO CITE THIS ANALYSIS", "=" * 25, "",
        "Text citation", "-------------", citation(m, rec), "",
        "BibTeX", "------", bibtex(m, rec), "",
        "The citation names the tool, its version and the exact model. It does not name an author or a publication; add those if your",
        "journal or institution requires them.", "",
        "Methods paragraph (edit to fit the paper)", "-----------------------------------------",
        methods_paragraph(m, rec).replace("`", ""), "",
        "References for the methods paragraph", "------------------------------------",
        *REFS, "",
    ])
