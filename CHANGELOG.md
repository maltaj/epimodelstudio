# Changes

## Unreleased (branch fitting-v2)
- New `fit_obs` module (groundwork for fitting): the observation model and the log-likelihood. A fit specification (a plain dict, kept apart from the model file and hashed on its own) says, per data series, the noise (Poisson, negative binomial with variance mean + phi mean^2, or Gaussian on the identity, square-root or log(1 + y) scale), the reporting fraction, the reporting period and its anchor (the row's time is the start or the end of the period), a baseline for cumulative counts, and which of the observation parameters are fixed or fitted with bounds. A compartment is read at the observation time; new infections are the infection-flagged flows ending in one population, added up over the reporting period (a host-vector model needs the population named); cumulative counts run from model time zero. `Likelihood(model, dataset, spec)(theta)` returns the log-likelihood, or -inf when the model cannot be simulated; `terms`, `predict` and `simulate` give the pieces. Counts noise refuses non-whole numbers; missing values are skipped; an irregular spacing needs the period stated. Likelihoods on different scales or noise families are not comparable. Tests: `tests/test_fit_obs.py` (32; the noise terms agree with scipy, weekly incidence equals the fall in S for a closed SIR, and the likelihood peaks at the true value on simulated data).
- New `fit_data` module (groundwork for fitting): reads a CSV file (UTF-8, comma, semicolon or tab; limits in `settings.DATA`), takes a mapping of the time column and of each data column to what it measures (a compartment, `new_infections` or `cumulative_new_infections`), and keeps only the mapped columns. Every other column is dropped on reading and only their number is recorded, so patient-level columns never reach a project file or a bundle. The kept data carries two SHA-256 checksums (the original file and the kept data); the second is checked again whenever a stored data record is loaded. Blank cells and NA are missing values; negative values, decimal commas, repeated headings, ragged rows and times that do not increase are refused with a message. `Dataset.summary()` holds counts and names but no values and no dates, for diagnostics. Tests: `tests/test_fit_data.py`.
- New `units.rescale_time_unit(model, unit)`: a copy of a model written in another time unit (rates per day to per week, durations, bounds and the horizon converted; states unchanged). Refused unless the model's time unit is declared, every parameter has a unit and every flow's units can be followed. A dimensionless result such as R0 does not change. Groundwork for fitting to data.
- New `fit_time` module: turns the time column of a data file into elapsed time in the model's unit (model time zero is the first date by default), suggests a time unit from the spacing, never guesses the unit of a numeric column, accepts irregular spacing, and states when a month or year is taken as a mean length. Tests: `tests/test_time_units.py`.
- Fix: the symbolic endemic-equilibrium solver could return a point that is not an equilibrium for a closed population. After the infected variables were divided out, an equation left with no state variable (for example -sigma*E) was dropped instead of being read as "no endemic solution", so a closed SEIR returned S = 0, E = gamma I / sigma with I free. The cross-check "Symbolic endemic equilibrium has zero vector field" failed (0/12) and the result was downgraded to NOT DECIDED. A closed SEIR now reports no endemic equilibrium and the check is skipped, as for a closed SIR. `ebola_legrand` (closed) had the same false solution, DERIVED but not an equilibrium (dE/dt non-zero), which the check did not catch; it now reports none. `siqr_adjusted` now gets its endemic equilibrium (vector field zero to 1e-20). Symbolic results for the other templates are unchanged; `siqs_standard` still depends on the time limit. Test: `tests/test_closed_endemic.py`.

## 0.11.3
- Release files: MIT licence (`LICENSE`), `CITATION.cff`, README for the public repository, wider `.gitignore`. Evidence records no longer use first-person wording.
This version joins two lines of work that both used the number 0.11.1: the one that renamed PROVED to DERIVED and added the sensitivity limit (0.11.1, 0.11.2 below), and the one that added two library models and the limit on the next-generation matrix.
- Saved results are now reused only if the model, the engine version and the report revision all match (new `REPORT_REVISION` setting), so a change to the printed output shows up without a version change.
- The equations printed in the report (HTML, Markdown, LaTeX) now collect like terms, e.g. B p r2 - B r2 appears as B r2 (p - 1). Each collected equation is checked to equal the original exactly; if that cannot be shown, the original form is printed. The analysis itself is unchanged.
- Fix: on Windows an analysis could stay on "Waiting for a free slot" with 0 running, because replacing the job file failed while the page was reading it. File access now retries, and a job that cannot start is marked failed with a message instead of waiting for ever.
- New start option `--share` and launchers `share.bat` / `share.sh`: the tool also listens on the local network so a phone on the same Wi-Fi can open it. Off by default; `start.bat` is unchanged.
- Two library models from Silal, Little, Barnes & White (2016), Health Systems 5(3):178-191: the SLBI model with drug therapy (Model 3) and its alternate stratified version (Model 6). The same parameters give different thresholds and endemic levels (R0 1.26 and 2.09 at 10% treatment), which is the paper's point about sensitivity to model structure. The paper's Models 2 and 4 use a fixed time delay and are not included.
- Large models no longer stall the analysis. Simplifying the next-generation matrix now has a time limit (20 s); past it, the report shows F and V as computed and evaluates R0 numerically, labelled CHECKED NUMERICALLY. A model with 8 infected compartments did not finish in 9 minutes before; it now completes.
- A max() or min() in a rate (for example a clamp such as max(0, 1 - M/K)) no longer stops the disease-free-state step. The branch active at the starting values is used, checked against the original equations, and the report says so. If no equilibrium can be found, the message is plain instead of a Python error.
- Compartment diagram (PDF and HTML reports): two compartments in the same row are now joined by a straight, horizontal arrow whatever the spacing of a saved layout, as long as no other box stands between them. Before, a straight arrow was drawn only at the default spacing, so a dragged layout gave curved arrows over the top. A curved arrow is now used only to pass over a box. An arrow that leaves a box and one that arrives at it no longer share an attachment point on the top edge. The live layout editor in the web app was not changed.

## 0.11.2
- The symbolic sensitivity step now has a time limit (10 s). If it runs out, the indices are computed numerically and the summary labels them CHECKED NUMERICALLY. Before, one template (malaria_chitnis) could run for more than 15 minutes in this step.
- Every symbolic step that reaches its time limit is now listed in the run record ("limits_reached") and in the `reproduce` output.
- Fix: the endemic-equilibrium time limit was read once at import, so changing the setting had no effect. It is now read when the step runs.
- The citation and BibTeX title now read "Epidemic Model Studio (epimodelstudio)". The web app heading is capitalised the same way.

## 0.11.1
- The label PROVED is now DERIVED everywhere (reports, summary, plain-language findings, web app, documentation).
- Fix: the R0 sensitivity indices carried a derived label even when R0 was only computed numerically (summary table, report section 8, LaTeX report). They now follow the label of R0.
- Fix: when the next-generation matrix has several non-zero eigenvalues, R0 is the largest one at the entered values. It is now labelled CHECKED NUMERICALLY, not DERIVED.

## 0.11.0
- Every analysis now carries a citation, a BibTeX entry and a methods paragraph (in the report, in `how_to_cite.txt` and with copy buttons in the Files tab).
- Reproducibility bundle: one zip with the model, run record, results, report, figures, a README and a checksum list. `python -m epimodelstudio reproduce <folder>` repeats the analysis from it.
- Project files: export and import, with the dragged label and marker positions. Saved projects can be renamed.
- Add a flow from the Model tab, including to a new compartment or to outside the model.
- About tab with the version and a "copy diagnostics" text.
- Help > Limits: what the labels mean and what the results do not cover.
- Diagram export as SVG or PNG (File menu). The report prints cleanly and has a print button when opened on its own.
- Dragged label positions now survive a reload with the working draft.
- Rate labels are kept off the lines of other arrows where there is room.
- The narrow-window layout scrolls as one column.
- Launcher: `start.bat` / `start.sh` / `start.py`; accepts `-port` as well as `--port`.

## 0.10.0
- Earlier version (see the spec for the full history).
