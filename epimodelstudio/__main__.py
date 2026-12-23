"""Command line:  python -m epimodelstudio <command> ...
  templates                         list the built-in models
  template NAME [file.json]         write a built-in model to a model file (default NAME.json)
  run model.json [outdir]           analyse a model file and write the report (HTML, LaTeX, PDF, model.json, run_record.json)
  fit job.json [outdir]             fit a model to data as described in a job file (see fit_job.py) and write the report, fit record and bundle
  reproduce <run folder>            rerun the analysis stored in a run folder and compare it with its run record
"""
import json
import os
import sys
from . import TEMPLATES, load_model, save_model, run, ModelError
from .repro import reproduce


def main(argv):
    for stream in (sys.stdout, sys.stderr):        # Windows consoles often default to a legacy code page that cannot print the maths symbols
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    cmd, args = argv[0], argv[1:]
    try:
        if cmd == "templates":
            print("\n".join(sorted(TEMPLATES))); return 0
        if cmd == "template" and args:
            if args[0] not in TEMPLATES: print(f"unknown template {args[0]!r}; try: python -m epimodelstudio templates"); return 2
            print("wrote", save_model(TEMPLATES[args[0]](), args[1] if len(args) > 1 else args[0] + ".json")); return 0
        if cmd == "run" and args:
            m = load_model(args[0]); out = args[1] if len(args) > 1 else "out"
            r = run(m, out); print(f"report written to {out}/ (PDF {'ok' if r['pdf_ok'] else 'not built'})"); return 0
        if cmd == "fit" and args:
            from . import fit_job as FJ
            out = args[1] if len(args) > 1 else "out"
            try:
                rec = FJ.run_job(json.load(open(args[0], encoding="utf-8")), out)
            except ValueError as e:                           # every problem with the job or the fit is a ValueError with a message that says what to change
                os.makedirs(out, exist_ok=True)
                json.dump(dict(error=str(e)), open(os.path.join(out, "fit_error.json"), "w", encoding="utf-8"))
                print("Fit error:", e); return 2
            print(f"{rec['label']}: {rec['statement']}\nreport and fit record written to {out}/"); return 0
        if cmd == "reproduce" and args:
            res = reproduce(args[0]); print(res["status"])
            if res.get("fit_status"): print("fit record:", res["fit_status"])
            for d in res["differences"]: print(" -", d)
            return 0 if res["status"] == "REPRODUCED" else 1
    except ModelError as e:
        print("Model error:", e); return 2
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
