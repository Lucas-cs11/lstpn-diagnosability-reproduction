"""Reproduce fixed-holdout risk, probability metrics and paired workpiece intervals."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import csv,json,sys,itertools
from pathlib import Path
import numpy as np
from reproduce_grouped_statistics import metric as vector_metric,risk as vector_risk
from replay_results import metric
ROOT=Path(__file__).resolve().parent.parent
methods=['finite_probability','logistic_regression','random_forest','histogram_gradient_boosting','gaussian_naive_bayes','catboost','class_prior']
keys=list(itertools.product(('total_duration','four_stage_duration'),methods))
def write(path,rows):
 cols=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='') as f:w=csv.DictWriter(f,cols);w.writeheader();w.writerows(rows)
def main():
 out=Path(sys.argv[1]);out.mkdir(exist_ok=False,parents=True)
 data={r['run_id']:r for r in csv.DictReader((ROOT/'data/duration_records.csv').open())}
 fixed={r['run_id']:r for r in csv.DictReader((ROOT/'data/fixed_holdout_split.csv').open())};ids=sorted((int(r) for r,q in fixed.items() if q['partition']=='test'));T=[data[str(i)] for i in ids];ids=np.array(ids);y=np.array([int(r['condition_label']) for r in T]);group=np.array([r['workpiece_id'] for r in T]);g,ix=np.unique(group,return_inverse=True);assert len(g)==1250 and all(np.bincount(ix)==2)
 z={(r['observation'],r['method'],int(r['run_id'])):r for r in csv.DictReader((ROOT/'results/predictions.csv').open()) if r['design']=='fixed_holdout'}
 P={k:np.array([[float(z[(*k,i)][col]) if z[(*k,i)][col] else np.nan for col in ('probability_empirical_prior','probability_equal_prior')] for i in ids]) for k in keys}
 common=np.logical_and.reduce([np.isfinite(p[:,0]) for p in P.values()]);assert common.sum()==2147
 scopes={'all_records':np.ones(len(ids),bool),'exclude_control_group':np.array([not r['condition'].startswith('001') for r in T]),'exclude_changed_control_group':np.array([not(r['condition'].startswith('001') and r['condition_label']=='1') for r in T])}
 metr=[];risk=[];cal=[]
 for k in keys:
  for scope,s0 in scopes.items():
   s=s0&common;ii=ids[s];yy=y[s];n=len(yy)
   for j,prior in enumerate(('empirical','equal')):
    p=P[k][s,j];w=np.ones(n) if j==0 else np.where(yy==1,n/(2*sum(yy==1)),n/(2*sum(yy==0)));hard=p>=.5;e=hard!=yy;conf=np.maximum(p,1-p);order=np.lexsort((ii,-conf));m=metric(p,yy,w);base=dict(observation=k[0],method=k[1],label_selection=scope,prior=prior)
    metr.append(dict(base,full=int(sum(s0)),scored=n,auroc=m[0],ba=m[1],brier=m[2],nll=m[3]))
    def add(den,cov,sel,requested,attainable):
     nacc=len(sel)
     rr=dict(base,denominator=den,target_percent=cov,requested=requested,attainable=attainable,accepted=nacc,error_count=int(e[sel].sum()),risk=float(np.average(e[sel],weights=w[sel])) if nacc else None,full_coverage=nacc/s0.sum(),conditional_coverage=nacc/n,normal_acceptance=int(sum(yy[sel]==0))/sum(s0&(y==0)),changed_acceptance=int(sum(yy[sel]==1))/sum(s0&(y==1)))
     risk.append(rr)
    for den,N in [('full_source',int(sum(s0))),('scored',n)]:
     for c in range(10,81,10):
      req=(N*c+99)//100;add(den,c,order[:req] if req<=n else np.array([],int),req,req<=n)
    sel=np.flatnonzero(conf>=.85);add('confidence_threshold',85,sel,len(sel),True)
    for b in range(10):
     a=(p>=b/10)&((p<(b+1)/10) if b<9 else p<=1);cal.append(dict(base,bin=b,n=int(sum(a)),mean_prediction=float(np.average(p[a],weights=w[a])) if a.any() else None,observed_fraction=float(np.average(yy[a],weights=w[a])) if a.any() else None))
 rng=np.random.default_rng(20261230);draw=rng.integers(0,len(g),(2000,len(g)));counts=np.array([np.bincount(r,minlength=len(g)) for r in draw])[:,ix][:,common];yy=y[common];ii=ids[common];boot={};point={}
 for k in keys:
  p=P[k][common,0];a,w=vector_metric(p,yy,counts,False);num,den,*_=vector_risk(p,yy,ii,counts,w,np.full(2000,2500),'full_source',20);boot[k]=np.column_stack([a,np.divide(num,den,out=np.full(2000,np.nan),where=den>0)])
  order=np.lexsort((ii,-np.maximum(p,1-p)));point[k]=np.r_[metric(p,yy,np.ones(len(p))),np.mean((p[order[:500]]>=.5)!=yy[order[:500]])]
 pairs=[(a,b,'same_view') for v in ('total_duration','four_stage_duration') for a,b in itertools.combinations([(v,m) for m in methods],2)]+[(('four_stage_duration',m),('total_duration',m),'same_method_across_views') for m in methods]
 ci=[]
 for a,b,typ in pairs:
  dif=boot[a]-boot[b]
  for j,m in enumerate(('auroc','ba','brier','nll','risk20')):
   ok=np.isfinite(dif[:,j]);v=dif[ok,j];ci.append(dict(comparison=typ,first_observation=a[0],first_method=a[1],second_observation=b[0],second_method=b[1],metric=m,point_delta=float(point[a][j]-point[b][j]),valid_bootstrap=int(ok.sum()),invalid_bootstrap=int(2000-ok.sum()),lo=float(np.quantile(v,.025)) if len(v) else None,hi=float(np.quantile(v,.975)) if len(v) else None))
 for f,r in [('metrics.csv',metr),('risk_coverage.csv',risk),('calibration.csv',cal),('paired_bootstrap.csv',ci)]:write(out/f,r)
 print('Fixed holdout:',len(ids),'records,',int(common.sum()),'common scores;',len(ci),'paired interval rows.')
if __name__=='__main__':main()
