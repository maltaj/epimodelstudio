import json, time
from epimodelstudio import fit_data as FD, fit_obs as FO, fit_opt as OPT, fit_profile as PR, fit_region as RG
from epimodelstudio.model import Model
counts=[3,8,28,75,221,291,255,235,190,126,70,28,12,5]
csv="day,in_bed\n0,\n"+"\n".join(f"{d},{c}" for d,c in enumerate(counts,1))+"\n"
open('./boarding_school_flu.csv','w').write(csv)
m=Model("SIR boarding school",["S","I","R"],{"beta":1.76,"gamma":0.46},
  [dict(src="S",dst="I",rate="beta*S*I/N",infection=True),dict(src="I",dst="R",rate="gamma*I")],["I"],dict(S=763.0,I=0.6,R=0.0),t_end=14.0)
m.declare(time_unit="day",pop_unit="people",param_info={"beta":dict(unit="1/day"),"gamma":dict(unit="1/day")})
ds=FD.load_csv(csv,{"time":"day","series":[{"column":"in_bed","name":"in_bed","quantity":"I"}]},numeric_time_unit="day")
print(ds.summary())
spec=dict(series=[dict(name="in_bed",noise="gaussian",sigma=15.0)])
ll=FO.Likelihood(m,ds,spec)
t=time.time()
fit=OPT.fit(ll,dict(parameters={"beta":dict(min=0.1,max=8.0,start=1.5),"gamma":dict(min=0.05,max=3.0,start=0.5)},initial={"I":dict(min=0.01,max=50,start=1.0)},n_starts=12,seed=1))
print("theta",fit.theta,"loglik",fit.loglik,"time",time.time()-t)
print([c for c in fit.checks])
pr=PR.profile(fit)
for i in pr.intervals: print(i["key"],i["lower"],i["upper"],i["lower_open"],i["upper_open"])
print([c["status"] for c in pr.checks])
json.dump(dict(theta=fit.theta,loglik=fit.loglik,intervals=[{k:v for k,v in i.items() if k!="curve"} for i in pr.intervals]),open('./result.json','w'),indent=1,default=str)

from epimodelstudio import fit_job as FJ, repro
job=dict(schema=FJ.SCHEMA,model=repro.model_to_doc(m),data=ds.to_dict(),spec=spec,
  settings=dict(parameters={"beta":dict(min=0.1,max=8.0,start=1.5),"gamma":dict(min=0.05,max=3.0,start=0.5)},initial={"I":dict(min=0.01,max=50,start=1.0)},n_starts=12,seed=1),
  options=dict(n_sets=200,ident_points=10,time_budget_s=900))
json.dump(job,open('./job.json','w'),indent=1)
