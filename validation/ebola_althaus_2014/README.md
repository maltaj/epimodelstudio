# Reproducing a published fit: Althaus (2014), Ebola in West Africa

Run 23 Dec 2026 on branch `fitting-v2`. Paper: C. L. Althaus, "Estimating the reproduction number of Ebola virus (EBOV) during the 2014 outbreak in West Africa", PLOS Currents Outbreaks, 2 September 2014 (arXiv:1408.3505). Text, Table 1 and Table 2 were supplied by the owner (attached text of the PMC version) and read from that text. `table.txt` is Table 1 (cumulative reported cases and deaths, WHO); `reproduce.py COUNTRY` writes `COUNTRY.csv` and `COUNTRY_result.json`.

## The published model and fit
SEIR with cumulative cases C (dC/dt = sigma E) and deaths D (dD/dt = f gamma I); N = 10^6; I0 = 1, C0 = 1; 1/sigma = 5.3 d and 1/gamma = 5.61 d fixed; beta(t) = beta exp(-k t) from the primary case (tau = 0); R0 = beta/gamma. Poisson likelihood on the cumulative counts of cases and deaths, Nelder-Mead, 95 % intervals from the likelihood profile. Fitted: beta, f, k, and for Sierra Leone and Liberia the date T of the primary case. Guinea's primary case date is fixed at 2 Dec 2013; Liberia's k is 0 (a likelihood ratio test in the paper).

## How it was set up in the tool
- Cumulative cases: the engine's `cumulative_new_infections` with baseline 1. It counts infection-flagged flows, so the flow E to I is flagged and S to E is not (the cases are onsets, as in the paper). Deaths: the compartment D read at each row. Both Poisson, reporting fraction 1.
- The model language is autonomous (rates cannot use t), so beta exp(-k t) is written as a control state X with X' = -kX, X(0) = 1, and the infection rate beta X S I / N. X adds one person to N (10^6 + 1). Only the time unit is declared (the unit check does not apply to X).
- Time zero: a blank first row at the primary case date.
- T is not fitted (the tool has no fitted time origin); for Sierra Leone and Liberia it is fixed at the paper's point estimates (23 Apr and 14 Apr 2014). Their intervals are therefore narrower than the paper's.
- The reproduction numbers are beta x 5.61, as in the paper; the engine's own R0 was not used (the flagged flow and X make it unreliable for this model).
- Twelve starts, seed 1.

## Results (tool against Table 2)
| | Guinea paper | Guinea tool | Sierra Leone paper | Sierra Leone tool (T fixed) | Liberia paper | Liberia tool (T fixed) |
|---|---|---|---|---|---|---|
| R0 | 1.51 (1.50-1.52) | 1.506 (1.497-1.516) | 2.53 (2.41-2.67) | 2.534 (2.498-2.571) | 1.59 (1.57-1.60) | 1.586 (1.583-1.589) |
| beta per day | 0.27 | 0.2685 | 0.45 (0.43-0.48) | 0.4517 (0.4452-0.4583) | 0.28 (0.28-0.29) | 0.2827 |
| f | 0.74 (0.72-0.75) | 0.737 (0.720-0.755) | 0.48 (0.47-0.50) | 0.484 (0.468-0.500) | 0.71 (0.69-0.74) | 0.710 (0.686-0.734) |
| k per day | 0.0023 (0.0023-0.0024) | 0.002335 (0.002258-0.002414) | 0.0097 (0.0085-0.0110) | 0.00973 (0.00934-0.01013) | 0 (fixed) | 0 (fixed) |

Every estimate agrees with the paper to the digits it gives, and Guinea's intervals agree too. Sierra Leone's and Liberia's intervals are narrower, as expected with T fixed.

## Findings about the tool
1. **The gradient check fails on all three fits, and the failure is false.** The check reports the largest component of the log-likelihood gradient on the search scale (16 for Guinea; threshold 0.1). Evaluated with smaller steps the same quantity is 15.8 at the check's step of 0.001, 0.16 at 1e-4 and 0.008 at 1e-5, falling by 100 for each tenfold smaller step, so it is finite-difference truncation error, not a gradient. The Newton decrement at the optimum is 1.2e-7 log-likelihood units and a BFGS polish gains exactly 0. With counts this large (information 5.5e6 in the sharpest direction, a standard deviation of about 4e-4 on the search scale) the check's fixed step is larger than the data's precision. A full job on these data would label the fit NOT DECIDED. Proposed fix (needs the owner's decision, since it changes a trust rule): judge convergence by the Newton decrement (expected loss in log-likelihood from the remaining gradient, compared with a small fraction of the profile threshold), or shrink the step with the curvature, instead of a fixed step with an absolute threshold.
2. **Time-varying rates are not supported.** The control-state stand-in is exact but clumsy and breaks units and the engine's R0. This matches the plan (seasonality and other time dependence later, under their own schema), and Limits already says so.
3. **No fitted time origin and no "sum of compartments" quantity.** Cases had to be expressed as a flagged flow. A fitted start date and a cases quantity (I + R + D) would make this paper straightforward.
4. The full job (report, record, identifiability) was not run for Ebola because of 1 to 3.
