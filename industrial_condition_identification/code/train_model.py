"""Optional reproduction of one model/view in one published evaluation design.

The split is fixed by the included manifest. All model construction, including
bandwidth, standardization and empirical class prior, uses the actual fitting
subset. Validation labels remain inside that outer training set.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):os.environ[k]='1'
import argparse,csv,json,time,math
from pathlib import Path
from decimal import Decimal
import numpy as np
import finite_law as H
from optimization import FullObjective,optimize,rationalize
ROOT=Path(__file__).resolve().parent.parent
GRID={'finite_probability':[1.,.1,.01],'logistic_regression':[.1,1.,10.],'random_forest':[6,None],'histogram_gradient_boosting':[15,31],'gaussian_naive_bayes':[1e-6,1e-9],'catboost':[4,6]}
read=lambda p:list(csv.DictReader(p.open()))
def encode(rows,view,finite=False):
 if view=='total_duration':
  return np.array([[int(Decimal(r['total_duration_s'])*10)] for r in rows],int) if finite else np.array([[float(r['total_duration_s'])] for r in rows],float)
 return np.array([[int(r[k]) for k in ('finding_ticks','thread_forming_ticks','pre_tightening_ticks','tightening_ticks')] for r in rows],int)
def init(m,p):
 from sklearn.pipeline import make_pipeline
 from sklearn.preprocessing import StandardScaler
 from sklearn.linear_model import LogisticRegression
 from sklearn.ensemble import RandomForestClassifier,HistGradientBoostingClassifier
 from sklearn.naive_bayes import GaussianNB
 from catboost import CatBoostClassifier
 seed=20261230
 if m=='logistic_regression':return make_pipeline(StandardScaler(),LogisticRegression(C=p,max_iter=500,random_state=seed))
 if m=='random_forest':return RandomForestClassifier(n_estimators=120,max_depth=p,n_jobs=1,random_state=seed)
 if m=='histogram_gradient_boosting':return HistGradientBoostingClassifier(max_leaf_nodes=p,max_iter=100,early_stopping=False,random_state=seed)
 if m=='gaussian_naive_bayes':return GaussianNB(var_smoothing=p)
 if m=='catboost':return CatBoostClassifier(iterations=120,depth=p,learning_rate=.08,verbose=False,allow_writing_files=False,thread_count=1,random_seed=seed)
 raise ValueError(m)
def fit(rows,m,v,p):
 y=np.array([int(r['condition_label']) for r in rows]);pi=float(y.mean())
 if m=='class_prior':return None,pi,{'status':'COMPLETE'}
 X=encode(rows,v,m=='finite_probability')
 if m=='finite_probability':
  obj=FullObjective(X,y,H.dictionary(X,y),p);res=optimize(obj)
  cert={k:val for k,val in res.items() if k not in ('theta','history')}
  if res['status']!='STATIONARY':return None,pi,cert
  return rationalize(obj,res),pi,cert
 obj=init(m,p).fit(X,y)
 return obj,pi,{'status':'COMPLETE'}
def predict(rows,model,m,v,pi):
 s=[r for r in rows if r['score_status']=='OK'];p=np.full(len(s),np.nan)
 if m=='class_prior':p[:]=pi
 elif model is not None:
  X=encode(s,v,m=='finite_probability')
  if m=='finite_probability':
   for i in range(0,len(X),32):
    _,mass=H.predict(X[i:i+32],model);den=(1-pi)*mass[:,0]+pi*mass[:,1];p[i:i+len(mass)]=np.divide(pi*mass[:,1],den,out=np.full(len(mass),np.nan),where=den>0)
  else:p=model.predict_proba(X)[:,1]
 lookup=dict(zip((r['run_id'] for r in s),p))
 return [dict(run_id=r['run_id'],score_status=r['score_status'] if r['score_status']!='OK' else 'OK' if np.isfinite(lookup[r['run_id']]) else 'NO_SCORE',probability_empirical_prior=float(lookup[r['run_id']]) if r['run_id'] in lookup and np.isfinite(lookup[r['run_id']]) else None) for r in rows]
def main():
 a=argparse.ArgumentParser();a.add_argument('--design',choices=['fixed_holdout','grouped_nested'],required=True);a.add_argument('--outer-fold',type=int,choices=[0,1,2],default=0);a.add_argument('--observation',choices=['total_duration','four_stage_duration'],required=True);a.add_argument('--method',choices=[*GRID,'class_prior'],required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--train',action='store_true',help='Run model fitting; omit for split validation only.');args=a.parse_args()
 if args.design=='fixed_holdout' and args.outer_fold!=0:raise ValueError('Fixed holdout has one test set.')
 d=read(ROOT/'data/duration_records.csv');f=read(ROOT/'data'/('fixed_holdout_split.csv' if args.design=='fixed_holdout' else 'grouped_nested_folds.csv'));index={r['run_id']:r for r in f}
 trainall=[];test=[];inner={}
 for r in d:
  q=index[r['run_id']];in_train=q['partition']=='train' if args.design=='fixed_holdout' else int(q['outer_test_fold'])!=args.outer_fold
  if in_train:
   if r['score_status']=='OK':
    trainall.append(r);inner[r['run_id']]=int(q['validation_fold'] if args.design=='fixed_holdout' else q[f'inner_fold_{args.outer_fold}'])
  else:test.append({k:v for k,v in r.items() if k not in ('condition_label','condition','location')})
 assert not {r['workpiece_id'] for r in trainall}&{r['workpiece_id'] for r in test} and len(set(inner.values()))==3
 for i in range(3):
  a0={r['workpiece_id'] for r in trainall if inner[r['run_id']]!=i};b0={r['workpiece_id'] for r in trainall if inner[r['run_id']]==i};assert not a0&b0
 print('Eligible training records:',len(trainall),'Test records:',len(test))
 if not args.train:return
 from threadpoolctl import threadpool_limits
 args.output.mkdir(exist_ok=False,parents=True);m=args.method;v=args.observation;ledger=[];complete=[]
 def cvfit(p,i):
  tr=[r for r in trainall if inner[r['run_id']]!=i];va=[r for r in trainall if inner[r['run_id']]==i]
  model,pi,res=fit(tr,m,v,p);st=res['status'];nll=None
  if st in ('COMPLETE','STATIONARY'):
   ss=predict(va,model,m,v,pi)
   if all(r['score_status']=='OK' for r in ss):
    q=np.clip([r['probability_empirical_prior'] for r in ss],1e-15,1-1e-15);yy=np.array([int(r['condition_label']) for r in va]);nll=float(np.mean(-yy*np.log(q)-(1-yy)*np.log1p(-q)))
  ledger.append(dict(parameter=p,inner_fold=i,status=st,validation_negative_log_likelihood=nll))
  return nll
 with threadpool_limits(limits=1):
  if m!='class_prior':
   for j,p in enumerate(GRID[m]):
    vals=[cvfit(p,i) for i in range(3)]
    if all(v is not None for v in vals):complete.append((sum(vals)/3,j,p))
   if not complete:
    (args.output/'validation.json').write_text(json.dumps(ledger,indent=2));raise RuntimeError('No complete candidate.')
   _,_,p=min(complete)
  else:p=None
  model,pi,res=fit(trainall,m,v,p);(args.output/'validation.json').write_text(json.dumps(dict(validation=ledger,selected_parameter=p,training_prior=pi,optimization=res),indent=2))
  pred=predict(test,model,m,v,pi)
  with (args.output/'predictions.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(pred[0]));w.writeheader();w.writerows(pred)
  if m=='finite_probability' and model is not None:(args.output/'model.json').write_text(json.dumps(model))
if __name__=='__main__':main()
