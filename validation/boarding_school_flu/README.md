# Reproducing a published fit: the 1978 English boarding school influenza outbreak

Run 23 Dec 2026 on branch `fitting-v2`. Files: `boarding_school_flu.csv` (the data, with a blank day 0 row, see below), `reproduce.py` (direct fit and profile), `job.json` (the same fit as one job for `python -m epimodelstudio fit job.json out/`), `fit_record.json` (the record that run wrote).

## The published fit being reproduced
Constructing Exact Confidence Regions on Parameter Manifolds of Non-Linear Models, arXiv:2211.03421, Section 3.4.2 (equations 23 to 25, Table 1, Figures 6 and 7 on pages 11 to 13, checked against the PDF itself on 23 Dec 2026). Closed SIR, dS/dt = -beta S I, dI/dt = beta S I - gamma I, N = 763; I(0) = I0 is a real-valued fitted parameter; the count of boys in bed on days 1 to 14 is compared with I(t); no published uncertainties, so sigma = 15 is assumed (a Gaussian likelihood). Data: 3, 8, 28, 75, 221, 291, 255, 235, 190, 126, 70, 28, 12, 5. Published maximum likelihood estimate (I0, beta, gamma) about (0.614, 0.00231, 0.458).

## How it was set up in the tool
- Quantity: the compartment I read at each row. Noise: Gaussian, identity scale, sigma fixed at 15. Reporting fraction fixed at 1.
- Time: the paper puts I0 at day 0 and the data on days 1 to 14. The tool takes time zero as the first data date, so the file carries a day 0 row with a blank count (a missing value is skipped, never zero). The data record shows 15 rows, 1 missing.
- The tool's unit check refuses the paper's form `beta*S*I` (person^2/day, not person/day). The tool's form is `beta*S*I/N` with N = 763, so beta_tool = 763 x beta_paper.
- S(0) is fixed at 763 (the paper uses 763 - I0, a difference of 0.6 boys).
- Twelve starts, seed 1; bounds beta 0.1 to 8, gamma 0.05 to 3, I0 0.01 to 50.

## Result
| | published | tool |
|---|---|---|
| beta (paper units) | 0.00231 | 0.002310 (beta_tool 1.7627) |
| gamma per day | 0.458 | 0.4579 |
| I0 | 0.614 | 0.616 |

All three agree to the digits the paper gives. Label ESTIMATED; every check passed (optimum not worse than any start, re-evaluation reproduces, gradient near zero, profile endpoints on the threshold).

95 % profile intervals (drop 1.92 in the log-likelihood): beta 0.002108 to 0.002536 (beta_tool 1.609 to 1.935); gamma 0.4293 to 0.4894; I0 0.268 to 1.287.

The paper shows no intervals for single parameters. It gives a 1 sigma joint (three-parameter) region built from the Fisher information scaled by 3.53 (the chi-square 68.3 % point for 3 degrees of freedom), with diagonal entries 0.23 (I0), 4.5e-8 (beta), 8.8e-4 (gamma). If those are the extents of that region, its projections are about beta 0.002310 +/- 2.1e-4, gamma 0.458 +/- 0.030 and I0 0.614 +/- 0.48, which correspond to a log-likelihood drop of 1.77. The tool's intervals correspond to a drop of 1.92, and their half-widths are 1.04 times larger than the paper's would be if scaled by sqrt(1.92/1.77); the observed half-widths (beta 2.14e-4, gamma 0.030, I0 about 0.51) match that scaling. The covariance in equation (25) is the Fisher-information covariance scaled by the chi-square 68.3 % quantile for 3 degrees of freedom (3.53), so the half-extent of the region's projection on one axis is the square root of its diagonal entry (quadratic approximation). The projections in Figure 7 (beta about 0.00215 to 0.0025, gamma about 0.43 to 0.485) agree with these numbers. The paper's region is a joint 1 sigma region and ours are single-parameter 95 % profile intervals, so the comparison is of widths at about the same likelihood drop, not of the same quantity.

## Other findings
- Identifiability: at the estimate the three quantities are separable (rank 3 of 3, weakest ratio 0.19). The verdict is CONFOUNDED AT SOME POINTS because at least one of ten random points inside the wide search bounds is rank deficient; this says the data design cannot separate the quantities everywhere in the box, not that they are confounded at the estimate.
- The tool's Gaussian likelihood with a fixed sigma is the paper's, not a model of count data; a Poisson or negative binomial fit of the same counts gives different intervals and is not compared here. Counts of boys in bed are prevalence, not incidence.
- A 2024 paper argues that the classic SEIR model fails on this outbreak; this check covers the SIR fit only.
