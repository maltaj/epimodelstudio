# Fitting a model to your data: guide for researchers (0.12.0 candidate)

This is a candidate version for a few researchers who have their own data. It is not released, and it is not the version used in the course. Please read "What this does not do" below before you rely on any number. Start the program as described in `START_HERE.md`.

## What you get
You give the program a model and a CSV file of counts over time. It finds the parameter values (and, if you choose, initial values) that make the model's curve match your data, and it reports:
- the best values, each with a 95 % interval (profile likelihood);
- a band around the fitted curve and the range of R0 over the parameter sets that fit about as well;
- a check of whether your data can tell the fitted quantities apart (identifiability);
- a report and a reproducibility bundle that hold your data, the settings and checksums, so the fit can be checked later.

The result carries a fourth label, **ESTIMATED**. It means: these values were estimated from these data under this observation model. It does **not** mean the model is true, or that the values will predict the future.

## Steps
1. **Make or open the model** as usual. Set the model's **time unit** (Setup). A fit needs a declared time unit (day, week, ...). Give each parameter you want to fit sensible lower and upper limits, because the search needs finite bounds.
2. **Tick the quantities to fit.** In the Parameters panel, tick "Fit this to the data" for each parameter, and give a start value and bounds. Everything not ticked stays fixed at its entered value.
3. Open the **Data** tab and follow its six parts from the top:
   - **1. Your data file.** Choose a CSV file. The first rows are shown.
   - **2. Which columns.** Pick the time column and the unit of one step, then one or more data columns and what each one measures (a compartment's size, the sum of several compartments such as I + R + D, new infections per period, or cumulative new infections). Long files (one row per region or per kind of count) need a choice: use one group, or add groups up after you confirm the list. Then press "Read the file with these choices".
   - **3. How the counts were measured.** For new infections, say whether the date marks the first or the last day of the period, and choose the noise (Poisson, negative binomial, Gaussian). A reporting fraction can be fixed or fitted.
   - **4. How your data will be read.** The program writes out, in plain words, what each row means. **Read these sentences and tick the confirmation.** A fit cannot start until you do, and the tick is withdrawn if you change anything above.
   - **5. Initial values to fit.** Optional. Tick a compartment to fit its starting value.
   - **6. Fit.** Choose what to compute (intervals, band, identifiability) and the time allowed (30 minutes by default). Press "Fit the model to the data". You can cancel.
4. Read the result in **Findings > Fit** and **Findings > Identifiability**, and in the full report (Files). Save the project (File > Save or Export) to keep the fit part: the draft model autosaves, the fit does not.

## Things worth knowing
- **Initial value at day 0.** The first data date is time zero of the model. If you want a quantity such as the number infected to start at day 0 and your first count is later, add a blank first row (a date, no values) so that the model's day 0 comes first. Blank cells are skipped, never read as zero.
- **Units.** The program checks the dimensions of every rate. A rate such as `beta*S*I` with beta in 1/day is refused; write `beta*S*I/N`.
- **Wide intervals are an answer.** An interval marked "not determined by these data" means the data do not pin that value down. Do not replace it with a number.
- **A clean identifiability result does not mean narrow intervals.** The test looks for exact confounding at the fitted values and at random points; weakly determined values can pass it. The intervals are the better guide.
- **Time allowed.** If the search for the best values is stopped by the time limit, the label is NOT DECIDED and the numbers should not be used. If only the interval or band calculation is stopped, the estimate stands and the report says which parts are missing.

## What this does not do
- Rates that change with time (seasonal or controlled): not supported.
- Caveat on the fitted start date (the time at which the epidemic began), which can be set in the Data tab (section 5, "When the epidemic began") or in a job file (`origin` in the observation spec). Fitting it together with the initial number infected gives a very flat region, because the two trade off in early growth: fit one and fix the other. Without it, the first data date is time zero, and you can fix an earlier start with a blank first row.
- Reporting delays, age groups, several regions fitted together with shared parameters, stochastic models.
- The lighter band ("where new data could fall") adds the noise of the observations but is approximate and has no guaranteed coverage. The R0 interval in the Estimates table is a profile interval, available when R0 has a numeric form and one fitted quantity moves it one way.
- Intervals are approximate (a chi-square approximation). In simulated tests they covered the truth 94 to 99 % of the time for most quantities and about 91 % for the reporting fraction and for rates with small counts, with about 12 observations. The report states the number of observations.
- The figure, the report and the downloads are kept by the server for a limited time. A saved project keeps the fit record (with the data); after reopening it, use "Rebuild them from this saved fit" to get the figure, report and downloads back. The program checks the record against the model and its data first and does not fit again; a record that was edited, or a model that has changed, is refused.

## Two published fits to try first
`validation/boarding_school_flu/` and `validation/ebola_althaus_2014/` hold data, the job file and a README each. Their estimates agree with the published tables. Run one before your own data to see what a normal result looks like.

## What to send back
Fill in `FEEDBACK_FITTING.md` and send it with the text from Help > About > Copy diagnostics. For a fit that looked wrong, also send the exported project (File > Export project) and the reproducibility bundle: both contain your data, so read them first and remove anything you do not want to share.
