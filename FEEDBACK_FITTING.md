# Epidemic Model Studio 0.12.0 candidate: feedback on fitting to data

Thank you for trying the fitting version. This form takes about 30 minutes plus the time of your own fit. There are no wrong answers: what did not work, or did not make sense, is the most useful thing you can tell us. Write "not tried" for anything you did not do. Please read `FITTING_GUIDE.md` first, and do not look up what a label means outside the program before Task C.

Before sending: this form and the files you attach may contain your data and your model. Read them and remove anything you do not want to share. [The owner decides, before sending, how the replies are stored and who reads them, and whether your institution needs a consent line.]

## 1. Your setup
1. Your field: ______
2. Computer: Windows / Mac / Linux. Version if you know it: ______
3. Browser: ______
4. Did the program start from START_HERE.md without help? Yes / No. Any error text: ______

## 2. Your data and model
1. What kind of counts do you have (cases per week, deaths, cumulative cases, prevalence, other)? ______
2. About how many rows? ______ One series or several? ______
3. Is the file one column per series, or one row per group (long)? ______
4. The model: a library model, a changed library model, or your own? ______
5. Roughly how many parameters did you try to fit? ______

## 3. Tasks
Please do these in order. If you get stuck, write down where and move on.

**Task A. A published fit (command line).** In the program's folder run `python -m epimodelstudio fit validation/boarding_school_flu/job.json out_school` (on Windows use `.venv\Scripts\python`). It takes a few minutes.
- Did you reach a result? Yes / No. Where did you get stuck? ______
- Did your estimates match the table in the README? Yes / No / Not checked ______

**Task B. Your own data.** Enter your data and fit your model.
- Did you manage to map the columns and read the file? Yes / Partly / No. What blocked you? ______
- The section "How your data will be read": were its sentences correct for your file? Yes / No. If not, what was wrong? ______
- Did the program ask for a choice you did not understand (for example the first or last day of a period, a group, a noise type)? Which one? ______
- Did the fit finish? Yes / No. How long did it take, and was the time allowed enough? ______
- Were the results what you expected? If not, what differed, and was the program or your expectation wrong? ______

**Task C. Reading the result.** Answer from what the screen and report tell you.
1. In your own words, what does the label ESTIMATED allow you to conclude? ______
2. What does it not allow you to conclude? ______
3. For one fitted value: what does its interval mean, and what would an interval marked "not determined by these data" tell you? ______
4. What does the Identifiability tab tell you about your fit? ______
5. Is there a number or sentence in the report that you would be afraid to quote, or that you find misleading? Which? ______

**Task D. Repeat and check.** Download the reproducibility bundle and follow its README, or run `python -m epimodelstudio reproduce <folder>`.
- Did it print REPRODUCED? Yes / No / Not tried. Anything unclear? ______

**Task E. Compare.** If you have fitted this model with other software, compare the estimates.
- Which software? ______ Were the estimates and intervals close? ______ If not, by how much and for which values? ______

## 4. If something looked wrong
One block for each problem.
1. What you did, step by step: ______
2. What you expected: ______
3. What happened instead (copy any error text): ______
4. Did it happen again on a second run? Yes / No
5. Attach a screenshot, the exported project (File > Export project), and the bundle, if you are willing to share them.

## 5. What is missing
1. What did you try to do that the program could not do? ______
2. Rank the three you would want most (1, 2, 3):
   - Rates that change with time (seasonal, interventions): ____
   - A fitted start date: ____
   - A quantity that adds compartments (for example cases = I + R + D): ____
   - Reporting delay: ____
   - Several regions fitted together: ____
   - A band that includes observation noise: ____
   - A profile interval for R0: ____
   - Bayesian fitting: ____
   - Something else: ____ ______
3. Would you use this for your own work? Would you cite a result from it? Why or why not? ______

## 6. Anything else
What was confusing, slow or annoying? What did you like? ______

## 7. What to send back
1. This form.
2. The text from Help > About > Copy diagnostics.
3. For any fit that looked wrong, the exported project and the bundle (they contain your data; see the note at the top).

---

## Notes for the owner (remove before sending)
- **What the questions measure.** Task B's reading-sentences item tests the confirmation step, which is the main protection against reading a file wrongly. Task C measures whether ESTIMATED, the intervals and the identifiability statement are understood; it is the fitting counterpart of the label-reading task in the first form. Section 5's ranking feeds the decision on the fitted start date, the sum-of-compartments quantity and time-varying rates (the last is not built).
- **Do not coach** on Task C: if asked what ESTIMATED means, say you will explain afterwards.
- **Task A needs `validation/boarding_school_flu`** (in the zip) and uses the command line, because that job's model is a document and not a library template. A walk-through of the Data tab for it is not written.
- **Consent, storage and ethics** are undecided in the paper plan. The attachments contain the researcher's data.
- **A few researchers are not a pilot.** Their answers show bugs, confusion and missing features. They do not support a claim about usability. The paper on the fitting version waits for them, and should say how many replied.
- **The time estimate** (30 minutes) is a guess and not measured.
