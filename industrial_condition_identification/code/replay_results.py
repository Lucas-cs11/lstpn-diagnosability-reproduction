"""Reproduce probability metrics and finite-law posterior evaluations from the released tables."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import csv,json,collections,math
from pathlib import Path
from decimal import Decimal
import numpy as np
import finite_law as H
ROOT=Path(__file__).resolve().parent.parent
read=lambda p:list(csv.DictReader(p.open(newline='')))
def metric(p,y,w):
 order=np.argsort(p,kind='stable');q=p[order];yy=y[order];ww=w[order];s=np.r_[0,np.flatnonzero(np.diff(q))+1]
 pos=np.add.reduceat(ww*(yy==1),s);neg=np.add.reduceat(ww*(yy==0),s)
 auc=float(np.dot(pos,np.cumsum(neg)-.5*neg)/(pos.sum()*neg.sum()))
 z=p>=.5;ba=.5*(w[z&(y==1)].sum()/w[y==1].sum()+w[~z&(y==0)].sum()/w[y==0].sum())
 p0=np.clip(p,1e-15,1-1e-15)
 return np.array([auc,ba,np.average((p-y)**2,weights=w),np.average(-y*np.log(p0)-(1-y)*np.log1p(-p0),weights=w)])
def encode(r,v):
 return [int(Decimal(r['total_duration_s'])*10)] if v=='total_duration' else [int(r[k]) for k in ('finding_ticks','thread_forming_ticks','pre_tightening_ticks','tightening_ticks')]
def main():
 data={r['run_id']:r for r in read(ROOT/'data/duration_records.csv')};fixed={r['run_id']:r for r in read(ROOT/'data/fixed_holdout_split.csv')};folds={r['run_id']:r for r in read(ROOT/'data/grouped_nested_folds.csv')}
 assert len(data)==len(fixed)==len(folds)==5000
 assert not {r['workpiece_id'] for r in fixed.values() if r['partition']=='train'}&{r['workpiece_id'] for r in fixed.values() if r['partition']=='test'}
 groups=collections.defaultdict(set)
 for r in folds.values():groups[r['workpiece_id']].add(r['outer_test_fold'])
 assert len(groups)==2500 and all(len(x)==1 for x in groups.values())
 raw=read(ROOT/'results/predictions.csv');seen=set();by=collections.defaultdict(list);maxodds=0.
 for r in raw:
  k=(r['design'],r['outer_fold'],r['run_id'],r['observation'],r['method']);assert k not in seen;seen.add(k);a=data[r['run_id']]
  assert r['score_status']==a['score_status']
  if r['design']=='fixed_holdout':assert fixed[r['run_id']]['partition']=='test'
  else:assert r['outer_fold']==folds[r['run_id']]['outer_test_fold']
  if r['score_status']=='OK':
   p=float(r['probability_empirical_prior']);q=float(r['probability_equal_prior']);pi=float(r['training_changed_prior']);assert 0<=p<=1 and 0<=q<=1 and 0<pi<1
   maxodds=max(maxodds,abs(q-p*(1-pi)/(p*(1-pi)+(1-p)*pi)))
  else:assert r['probability_empirical_prior']==r['probability_equal_prior']==''
  by[(r['design'],r['outer_fold'],r['observation'],r['method'])].append(r)
 assert len(seen)==105000 and maxodds<=1e-12
 # Stored rational class-conditional laws, including one-dimensional and four-dimensional views.
 e=0.;n=0
 for (d,o,v,m),rs in by.items():
  if m!='finite_probability':continue
  model_name=f'fixed_holdout_{v}.json' if d=='fixed_holdout' else f'grouped_nested_fold{o}_{v}.json'
  model=json.loads((ROOT/'models'/model_name).read_text())
  valid=[r for r in rs if r['score_status']=='OK']
  for i in range(0,len(valid),32):
   s=valid[i:i+32];X=np.array([encode(data[r['run_id']],v) for r in s],int);q,mass=H.predict(X,model);pi=np.array([float(r['training_changed_prior']) for r in s]);p=pi*mass[:,1]/((1-pi)*mass[:,0]+pi*mass[:,1])
   e=max(e,float(np.max(abs(p-np.array([float(r['probability_empirical_prior']) for r in s])))),float(np.max(abs(q-np.array([float(r['probability_equal_prior']) for r in s])))))
   n+=len(s)
 assert e<=1e-10
 metrics_error=0.;count=0
 for d,fn in [('fixed_holdout','fixed_holdout_metrics.csv'),('grouped_nested','grouped_nested_aggregate_metrics.csv')]:
  for r in read(ROOT/'results'/fn):
   if d=='grouped_nested' and r['fold']!='weighted':continue
   v=r['observation'];m=r['method'];reg=r['prior'];scope=r['label_selection'];values=[];weight=[]
   for o in (['0'] if d=='fixed_holdout' else ['0','1','2']):
    s=[q for q in by[d,o,v,m] if q['score_status']=='OK']
    if scope=='exclude_control_group':s=[q for q in s if not data[q['run_id']]['condition'].startswith('001')]
    elif scope=='exclude_changed_control_group':s=[q for q in s if not(data[q['run_id']]['condition'].startswith('001') and data[q['run_id']]['condition_label']=='1')]
    y=np.array([int(data[q['run_id']]['condition_label']) for q in s]);p=np.array([float(q['probability_empirical_prior' if reg=='empirical' else 'probability_equal_prior']) for q in s]);w=np.ones(len(y)) if reg=='empirical' else np.where(y==1,len(y)/(2*sum(y==1)),len(y)/(2*sum(y==0)))
    values.append(metric(p,y,w));weight.append(len(s))
   val=np.average(values,axis=0,weights=weight);reported=np.array([float(r[k]) for k in ('auroc','ba','brier','nll') if k in r] or [float(r[k]) for k in ('AUROC','BA','Brier','NLL')])
   metrics_error=max(metrics_error,float(np.max(abs(val-reported))));count+=1
 assert metrics_error<1e-10
 print(json.dumps(dict(source_records=len(data),prediction_records=len(raw),finite_law_probability_checks=n,maximum_posterior_error=e,maximum_prior_conversion_error=maxodds,metric_rows=count,maximum_metric_error=metrics_error),indent=2))
if __name__=='__main__':main()
