"""The reproducibility bundle: one zip with the model, the run record, the results, the report and a checksum list, so that a
reviewer or a colleague can repeat the analysis and confirm the numbers."""
import hashlib, os, zipfile

BUNDLE_NAME = "reproducibility_bundle.zip"
# order matters only for the README; files that were not produced (for example the PDF without LaTeX) are left out
CONTENT = [
    ("model.json", "the model, exactly as analysed"),
    ("model_before_fit.json", "the model the fit was made on (model.json is this model with the fitted values put in)"),
    ("fit_record.json", "the fit: data as read, specification, settings, estimates, intervals, checks and hashes"),
    ("run_record.json", "tool version, software versions, every numerical setting, model hash and results digest"),
    ("results.json", "the results as data"),
    ("how_to_cite.txt", "citation, BibTeX and a methods paragraph"),
    ("report.html", "the report (all views)"),
    ("report.pdf", "the report as PDF"),
    ("report.md", "the report as Markdown"),
    ("report.tex", "the report as LaTeX source"),
]
README = """REPRODUCIBILITY BUNDLE
======================
Model: {name}
Tool: epimodelstudio {version}
Model hash (SHA-256): {hash}
Results digest (SHA-256): {digest}
Created (UTC): {created}

Files
-----
{files}
- SHA256SUMS.txt: a checksum for every file here; use it to confirm nothing changed.

To repeat the analysis
----------------------
1. Unzip this bundle into an empty folder.
2. Install the tool (see START_HERE.md in the tool's folder), then run:
       python -m epimodelstudio reproduce <the folder>
3. The command recomputes the results and prints REPRODUCED when they match the results digest above, or DIFFERS with the reasons
   (for example a different tool version or different software versions; these are listed in run_record.json).
   If the bundle holds fit_record.json, the command also rebuilds the likelihood from the embedded data and checks that the recorded
   estimates give the recorded log-likelihood (it does not repeat the fit).

To check the files
------------------
On Linux or macOS:   sha256sum -c SHA256SUMS.txt
On Windows (PowerShell):   Get-FileHash <file> -Algorithm SHA256   and compare with SHA256SUMS.txt

All random sampling in the analysis uses fixed seeds, so a rerun with the same versions gives the same numbers.
"""


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def write_bundle(outdir, rec):
    """Write reproducibility_bundle.zip into outdir and return its path."""
    present = [(n, d) for n, d in CONTENT if os.path.isfile(os.path.join(outdir, n))]
    pics = sorted(f for f in os.listdir(outdir) if f.endswith(".png"))
    names = [n for n, _ in present] + pics
    readme = README.format(
        name=rec["model"]["name"], version=rec["engine"]["version"], hash=rec["model"]["hash_sha256"], digest=rec["results_digest_sha256"],
        created=rec["created_utc"], files="\n".join([f"- {n}: {d}" for n, d in present] + ([f"- {len(pics)} figure files (.png)"] if pics else [])))
    sums = "".join(f"{_sha(os.path.join(outdir, n))}  {n}\n" for n in names)
    path = os.path.join(outdir, BUNDLE_NAME)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", readme)
        for n in names:
            z.write(os.path.join(outdir, n), n)
        z.writestr("SHA256SUMS.txt", sums)
    return path
