"""Coverage study for the profile-likelihood intervals (fitting step 5, run 21 Dec 2026).
Simulates data from a closed SIR (beta 0.4, gamma 0.2, reporting fraction 0.4 or 0.004, negative binomial phi 0.02, 12 weekly rows, seeds 1000...),
fits, profiles at 95 %, and counts how often each interval holds the true value.  Run: python validation/coverage_profile.py CASE N
with CASE one of beta, beta_gamma, beta_rho, beta_small, beta_gamma_small (writes /tmp/cov/CASE.jsonl; needs the tests folder on the path).
Not part of the test suite (it takes about an hour)."""
import sys, json, time
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "tests"))
import numpy as np
import test_fit_profile as T
from epimodelstudio import fit_obs as FO, fit_opt as OPT, fit_profile as PR

TRUTH = {"beta": 0.4, "gamma": 0.2, "cases:reporting_fraction": 0.4}

SMALL = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=0.004)])

def make(seed, case):
    small = case.endswith("_small")
    base = case[:-6] if small else case
    spec_true = SMALL if small else T.SPEC
    data = T.synth(spec_true, seed=seed)
    if base == "beta":
        spec = spec_true; settings = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=3, seed=1)
    elif base == "beta_gamma":
        spec = spec_true; settings = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0), "gamma": dict(min=0.02, max=2.0, start=0.5)}, n_starts=5, seed=1)
    elif base == "beta_rho":
        spec = dict(series=[dict(name="cases", anchor="start", noise="negbin", dispersion=0.02, reporting_fraction=dict(fit=True, min=0.05, max=1.0, start=0.6))])
        settings = dict(parameters={"beta": dict(min=0.05, max=3.0, start=1.0)}, n_starts=5, seed=1)
    return data, spec, settings

def rep(args):
    seed, case = args
    t0 = time.perf_counter()
    try:
        data, spec, settings = make(seed, case)
        fit = OPT.fit(T.FO.Likelihood(T.sir_model(), data, spec), settings)
        pr = PR.profile(fit)
        out = dict(seed=seed, case=case, ok=True, status=pr.status, checks=[c["status"] for c in pr.checks], better=pr.better is not None, intervals={})
        for i in pr.intervals:
            t = TRUTH[i["key"]]
            out["intervals"][i["key"]] = dict(est=i["estimate"], lo=i["lower"], hi=i["upper"], lo_open=i["lower_open"], hi_open=i["upper_open"], covers=bool(i["lower"] <= t <= i["upper"]))
    except Exception as e:
        out = dict(seed=seed, case=case, ok=False, error=repr(e)[:200])
    out["seconds"] = round(time.perf_counter() - t0, 1)
    return out

if __name__ == "__main__":
    case, n = sys.argv[1], int(sys.argv[2])
    from multiprocessing import Pool
    with Pool(2) as p, open(f"/tmp/cov/{case}.jsonl", "w") as f:
        for r in p.imap_unordered(rep, [(1000 + s, case) for s in range(n)]):
            f.write(json.dumps(r) + "\n"); f.flush()
