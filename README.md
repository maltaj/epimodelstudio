# Epidemic Model Studio (epimodelstudio)

Epidemic Model Studio takes a deterministic compartment model (drawn on a canvas, entered as a file, or built from a questionnaire) and returns the diagram, equations, next-generation reproduction number, stability analysis, simulations and a report. Every statement in the report carries one of three labels: DERIVED, CHECKED NUMERICALLY or NOT DECIDED. Automatic cross-checks recompute the symbolic results numerically, and a run record with a `reproduce` command lets an analysis be repeated.

**Status.** Research software under development; version 0.11.3. The labels describe the mathematics of the model as entered. They do not say that a model matches a disease, and the program does not certify a model. Known limits are in the Help > Limits page of the app and in `CHANGELOG.md`.

**Install and run.** Python 3.11 or later. `pip install epimodelstudio`, or from a clone: `pip install -r requirements.txt` and run `start.sh` (Linux, macOS) or `start.bat` (Windows). See `START_HERE.md`.

**Tests.** `pip install -e ".[test]"` then `python -m pytest tests`. One browser test needs Playwright and is skipped or fails without it.

**Repository.** https://github.com/maltaj/epimodelstudio

**Citation.** See `CITATION.cff` (every run also writes `how_to_cite.txt`). **Licence.** MIT, see `LICENSE`.

---

# epimodelstudio (analysis engine)
Define a compartment model as flows -> get diagram, ODEs, well-posedness, DFE, R0 (next-generation matrix),
Routh-Hurwitz stability, endemic equilibrium, R0 sensitivity, simulations, and an HTML/Markdown report.

    pip install -r requirements.txt
    python -m epimodelstudio run my_model.json my_run        (see the command line below)
    python -m pytest tests                              (needs: pip install pytest)
    python -m epimodelstudio reproduce my_run                 (repeat a run and compare it with its run record)

Every run folder also holds `how_to_cite.txt` and `reproducibility_bundle.zip`. Changes by version are in `CHANGELOG.md`.

Mark each flow that is a NEW infection with infection=True (that is what lets R0 be derived automatically).
Status labels in the report: DERIVED / CHECKED NUMERICALLY / NOT DECIDED.
Backward bifurcation (Castillo-Chavez & Song) and LaTeX/PDF export are built. Lyapunov/global-DFE module (T3) and multi-infected models incl. numeric fallbacks (T6) are built. The web interface (canvas, API, advisor, library of templates) is built; see `START_HERE.md`.

**Just want to use the tool on your own computer?** See `START_HERE.md` (double-click `start.bat` on Windows, or run `./start.sh`). **Hosting a small pilot?** See `DEPLOY_CLOUD_RUN.md` (a `Dockerfile` is included).

## Windows quick start for the command-line engine (PowerShell or Command Prompt)
Use a virtual environment inside the project folder so the libraries do not touch your other Python installs.

    cd path\to\epimodelstudio_tool
    py -3.13 -m venv .venv            (any Python 3.11 or newer; run `py -0` to list the ones you have)
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python -m epimodelstudio templates
    .venv\Scripts\python -m epimodelstudio template seir_demography my_model.json
    .venv\Scripts\python -m epimodelstudio run my_model.json my_run

Calling `.venv\Scripts\python` directly means you never need to "activate" the environment (activation can be blocked by PowerShell policy).
Open `my_run\report.html` in a browser. A PDF is built only if LaTeX is installed (MiKTeX or TeX Live); without it you still get the HTML report and
the `report.tex` source.

Notes
- On Windows the time-limited symbolic steps start a fresh process each time, which takes a few seconds (importing SymPy and SciPy); runs are slower than on
  Linux or macOS but give the same results. The time limit counts only the work itself, not the start-up.
- If you call the engine from your own script on Windows, put the calls under `if __name__ == "__main__":` (a Python requirement for programs that start
  child processes).

## Units and durations (model file format 2)

A model file may declare what its numbers mean. Files without this (format 1) still load, with a notice.

```json
"time_unit": "day",                 // hour | day | week | month | year | unspecified
"population_unit": "proportion",    // people | individuals | animals | proportion | unspecified
"parameters": {
  "beta":  {"value": 0.6, "unit": "1/day", "label": "Transmission rate", "min": 0.3, "max": 0.9, "source": "your reference"},
  "sigma": {"duration": 5, "label": "Latent period"},                    // 5 days  ->  rate 0.2 per day
  "mu":    {"duration": 70, "duration_unit": "year"},                     // converted to a daily rate
  "gamma": 0.1428                                                         // a bare number is still fine
},
"observations": [{"name": "weekly cases", "quantity": "new_infections", "reporting_fraction": 0.3, "time_unit": "week"}]
```

* The tool converts everything to the model's time unit (1 year = 365.25 days) and checks that every flow has units of "population per time". If every parameter has a unit, a mismatch is an error; if only some do, it is a warning.
* Bounds, labels, sources and observations are stored and shown but do not change the model hash; units do.
* `observations` is reserved for later data comparison. It is checked but not used yet.
* The built-in templates carry units and parameter names but no literature sources.

## Views and the plain-language summary

`report.html` opens on an **Overview** with four buttons at the top. The analysis is the same in every view; only what is shown changes.

* **Overview** (default): the findings in plain sentences, each with its trust label, a "Read with care" list, the diagram and the outbreak curve.
* **Epidemiology**: the Overview plus the technical summary table, outcome measures, all figures and the sensitivity results.
* **Mathematics**: equations, derivations and proofs, verification and reproducibility.
* **Everything**: all of it (this is also `report.md`).

The plain sentences are built from the results, not written by hand. A derived result is stated plainly; a numerically checked one is worded as evidence ("the numbers indicate", "in the simulation"); an undecided one says it could not be decided. If any automatic cross-check fails, a warning comes first. The LaTeX/PDF report carries the same plain panel before its summary table.

## Running the API (for the web app)

```
pip install -r requirements-api.txt
python -m epimodelstudio_api --port 8000          # http://127.0.0.1:8000/api/docs lists every endpoint
```

| Endpoint | What it does |
|---|---|
| `GET /api/health` | engine version and number of running analyses |
| `GET /api/templates`, `GET /api/templates/{name}` | the 12 built-in models; the second returns the model file |
| `POST /api/models/validate` | checks a model file; returns a summary (parameters with units, warnings) and the normalised file. Nothing is stored |
| `POST /api/models/diagram` | the compartment diagram as a PNG |
| `POST /api/analyses` | starts an analysis (202), or returns the finished one for an identical model (200, `cached: true`) |
| `GET /api/analyses/{id}` | status; when done, `results` (plain-language findings, summary, outcome measures, verification) and the list of files |
| `GET /api/analyses/{id}/files/{name}` | `report.html` (four views), `report.pdf`, `report.md`, `report.tex`, `latex_bundle.zip`, figures, `model.json`, `run_record.json`, `results.json` |
| `DELETE /api/analyses/{id}` | cancels a running analysis and deletes the run |

Safety: every model is checked before a job exists (safe rate parser, size and complexity limits, request size limit); each analysis runs in its own process with a time limit and is killed with everything it started; report pages are served in a sandbox; text typed by the user is escaped in reports. There are no accounts yet, so run it on your own machine or behind a login. Limits can be changed with `EPIMODELSTUDIO_*` environment variables (see `epimodelstudio_api/config.py`).


## Web app

The browser app (React canvas) lives in `web/`; the built copy in `web/dist/` is served by the API server, so Node is only needed to change the app.

```
pip install -r requirements.txt -r requirements-api.txt
python -m epimodelstudio_api --port 8000      # then open http://127.0.0.1:8000
```

Develop the front end: `cd web && npm install && npm run dev` (proxies to the server), tests `npm test`, rebuild `npm run build`.
Browser end-to-end tests (`tests/test_web_e2e.py`) need Playwright and Chrome (`CHROME_PATH` if not at a standard location) and are skipped otherwise.
The report's equations are drawn by MathJax from a CDN, so the HTML report needs internet for them; the PDF does not.

Run the program from a normal local folder (for example `C:\epimodelstudio`), not from OneDrive, Dropbox or another synced folder: each analysis loads thousands of small files and syncing makes that many times slower.

## Licence

MIT. See the file `LICENSE`.
