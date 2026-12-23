"""Reproduce Althaus (2014) SEIR fits to cumulative Ebola cases and deaths (Guinea; Sierra Leone and Liberia with the primary-case date fixed).
Data: Table 1 of the paper, parsed from table.txt (tab separated). Run: python reproduce.py COUNTRY   (guinea, sierra_leone, liberia)"""
import sys, json, datetime as dt
from epimodelstudio import fit_data as FD, fit_obs as FO, fit_opt as OPT, fit_profile as PR
from epimodelstudio.model import Model

COL = {"guinea": (1, 2, "2013-12-02", None), "sierra_leone": (3, 4, "2014-04-23", None), "liberia": (5, 6, "2014-04-14", 0.0)}  # cases col, deaths col, primary case date, fixed k
country = sys.argv[1]; here = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
cc, dc, t0s, kfix = COL[country]; t0 = dt.date.fromisoformat(t0s)
rows = []
for line in open(here + "/table.txt"):
    p = line.rstrip("\n").split("\t")
    if len(p) < 3 or not p[0].strip()[:2].isdigit(): continue
    d = dt.datetime.strptime(p[0].strip(), "%d %b %Y").date()
    c = p[cc].strip() if len(p) > cc else ""; de = p[dc].strip() if len(p) > dc else ""
    if c or de: rows.append(((d - t0).days, c, de))
csv = "day,cases,deaths\n0,,\n" + "\n".join(f"{d},{c},{de}" for d, c, de in rows if d > 0) + "\n"      # a blank row at the primary case date puts model time zero there
open(f"{here}/{country}.csv", "w").write(csv)

N = 1e6
m = Model("Ebola SEIR with deaths", ["S", "E", "I", "R", "D", "X", "Y"], {"beta": 0.27, "k": 0.002, "f": 0.7, "sigma": 1 / 5.3, "gamma": 1 / 5.61},
          [dict(src="S", dst="E", rate="beta*X*S*I/N"),
           dict(src="E", dst="I", rate="sigma*E", infection=True),        # flagged so that the cases C = sum of E -> I flows can be observed (see README)
           dict(src="I", dst="R", rate="(1-f)*gamma*I"), dict(src="I", dst="D", rate="f*gamma*I"),
           dict(src="X", dst="Y", rate="k*X")],              # X(t) = exp(-k t): the autonomous stand-in for the paper's beta(t) = beta exp(-k t); one person in N = 10^6,
          ["I", "D"], dict(S=N - 1, E=0.0, I=1.0, R=0.0, D=0.0, X=1.0, Y=0.0), t_end=250.0)
m.declare(time_unit="day")     # only the time unit: X is a control state, not a head count, so population and rate units are left undeclared
ds = FD.load_csv(csv, {"time": "day", "series": [{"column": "cases", "name": "cases", "quantity": "cumulative_new_infections"}, {"column": "deaths", "name": "deaths", "quantity": "D"}]}, numeric_time_unit="day")
spec = dict(series=[dict(name="cases", noise="poisson", baseline=1.0), dict(name="deaths", noise="poisson")])
params = {"beta": dict(min=0.05, max=2.0, start=0.3), "f": dict(min=0.05, max=1.0, start=0.6)}
if kfix is None: params["k"] = dict(min=1e-4, max=0.1, start=0.003)
else: m.parameters["k"] = kfix
ll = FO.Likelihood(m, ds, spec)
fit = OPT.fit(ll, dict(parameters=params, n_starts=12, seed=1))
out = dict(country=country, n_rows=len(rows), theta=fit.theta, loglik=fit.loglik, R0=fit.theta["beta"] * 5.61, checks=[(c["key"], c["status"]) for c in fit.checks])
pr = PR.profile(fit)
out["intervals"] = {i["key"]: [i["lower"], i["upper"], i["lower_open"], i["upper_open"]] for i in pr.intervals}
out["R0_interval"] = [out["intervals"]["beta"][0] * 5.61, out["intervals"]["beta"][1] * 5.61]
out["profile_checks"] = [c["status"] for c in pr.checks]
print(json.dumps(out, indent=1, default=str)); json.dump(out, open(f"{here}/{country}_result.json", "w"), indent=1, default=str)
