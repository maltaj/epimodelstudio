"""Machine-readable results (results.json), written next to every report. The web front end reads this instead of parsing the report.

Texts follow the report's own conventions: the plain-language sentences are plain text; summary and metric texts contain LaTeX between
dollar signs and Markdown bold, to be rendered by the client. Nothing here is computed again: it is a view of the analysis dict."""
import numbers
from . import plain as PL
from . import cite as CITE
from . import verify as V
from .settings import ENGINE_VERSION
from .summary import summary as make_summary

SCHEMA = "epimodel-results/1"


def _num(x):
    return float(x) if isinstance(x, numbers.Real) and not isinstance(x, bool) else None


def results_dict(m, r, pdf_ok=False):
    pl = PL.plain(m, r)
    vr = r.get("verif") or {}
    rows = vr.get("rows", [])
    return dict(
        schema=SCHEMA, engine_version=ENGINE_VERSION, name=m.name, model_hash=m.hash,
        time_unit=m.time_unit, population_unit=m.pop_unit, compartments=list(m.compartments), infected=list(m.infected),
        plain=dict(headline=pl["headline"], headline_label=pl["headline_label"], trust=pl["trust"], cautions=pl["cautions"],
                   points=[dict(key=p["key"], label=p["label"], text=p["text"], basis=p["basis"], see=p["see"], terms=p["terms"]) for p in pl["points"]],
                   terms=pl["terms"]),
        summary=[dict(item=i, text=t, label=l) for i, t, l in make_summary(m, r)],
        metrics=[dict(key=x["key"], name=x["name"], label=x["label"], text=x["text"], value=_num(x.get("value")),
                      conditions=list(x["conditions"]), checks=[dict(status=c["status"], name=c["name"], detail=c["detail"]) for c in x["checks"]])
                 for x in r.get("metrics", {}).get("rows", [])],
        verification=dict(passed=sum(x["status"] == V.PASS for x in rows), total=sum(x["status"] != V.SKIP for x in rows), any_fail=bool(vr.get("any_fail")),
                          rows=[dict(status=x["status"], name=x["name"], detail=x["detail"]) for x in rows]),
        warnings=list(m.warnings) + list(getattr(m, "dfe_notes", [])),
        pdf=bool(pdf_ok),
        cite=dict(citation=CITE.citation(m, r["record"]), bibtex=CITE.bibtex(m, r["record"]), methods=CITE.methods_paragraph(m, r["record"], r.get("fit")).replace("`", ""))
        if r.get("record") else None)
