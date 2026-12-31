"""Reproduce grouped nested workpiece evaluation from the released probabilities."""
import os
for n in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[n]='1'
import csv,json,hashlib,sys,itertools,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent.parent
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
METHODS=['finite_probability','logistic_regression','random_forest','histogram_gradient_boosting','gaussian_naive_bayes','catboost','class_prior'];KEYS=list(itertools.product(('total_duration','four_stage_duration'),METHODS))
COVER=[(d,c) for d in ('full_source','common_scored') for c in range(10,81,10)]+[('threshold',85)]
METRICS=['AUROC','BA','Brier','NLL']+[f'risk_{d}_{c}' for d,c in COVER]
def divide(a,b):
 a=np.asarray(a,float);b=np.asarray(b,float);return np.divide(a,b,out=np.full(np.broadcast_shapes(a.shape,b.shape),np.nan),where=b>0)
def write(p,rows):
 cols=list(dict.fromkeys(k for r in rows for k in r));q=p.with_suffix(p.suffix+'.tmp')
 with q.open('w',newline='') as f:
  w=csv.DictWriter(f,cols);w.writeheader();w.writerows(rows);f.flush();os.fsync(f.fileno())
 os.replace(q,p)
def metric(prob,y,count,equal):
 n=count.sum(1);pos=count[:,y==1].sum(1);neg=count[:,y==0].sum(1);w=count.astype(float)
 if equal:w[:,y==0]*=divide(n,2*neg)[:,None];w[:,y==1]*=divide(n,2*pos)[:,None]
 order=np.argsort(prob,kind='stable');q=prob[order];starts=np.r_[0,1+np.flatnonzero(np.diff(q))]
 wp=count[:,order]*(y[order]==1);wn=count[:,order]*(y[order]==0)
 gp=np.add.reduceat(wp,starts,axis=1);gn=np.add.reduceat(wn,starts,axis=1)
 auc=divide((gp*(np.cumsum(gn,axis=1)-.5*gn)).sum(1),pos*neg)
 hard=prob>=.5;ba=.5*(divide(count[:,hard&(y==1)].sum(1),pos)+divide(count[:,~hard&(y==0)].sum(1),neg))
 brier=divide(w@((prob-y)**2),w.sum(1));clip=np.clip(prob,1e-15,1-1e-15);nll=divide(w@(-y*np.log(clip)-(1-y)*np.log1p(-clip)),w.sum(1))
 M=np.column_stack((auc,ba,brier,nll));M[(pos==0)|(neg==0),:]=np.nan
 return M,w
def risk(prob,y,ids,count,w,full,den,cov):
 order=np.lexsort((ids,-np.maximum(prob,1-prob)));c=count[:,order];tot=c.sum(1);err=((prob>=.5)!=y)[order]
 if den=='threshold':take=c*(np.maximum(prob,1-prob)[order]>=.85);k=take.sum(1);valid=np.ones(len(k),bool)
 else:
  d=full if den=='full_source' else tot;k=(d*cov+99)//100;valid=(k>0)&(k<=tot);take=np.minimum(c,np.maximum(k[:,None]-(np.cumsum(c,axis=1)-c),0))
 per=divide(w[:,order],np.where(c>0,c,1));per=np.nan_to_num(per,nan=0.);wt=take*per;num=np.where(valid,(wt*err).sum(1),np.nan);dd=np.where(valid,wt.sum(1),np.nan)
 return num,dd,take,order,valid,k
def load():
    data=sorted(csv.DictReader((HERE/'data/duration_records.csv').open()),key=lambda r:int(r['run_id']))
    fmap={r['run_id']:r for r in csv.DictReader((HERE/'data/grouped_nested_folds.csv').open())}
    z={}
    for r in csv.DictReader((HERE/'results/predictions.csv').open()):
        if r['design']=='grouped_nested':
            k=(r['observation'],r['method'],r['run_id']);assert k not in z;z[k]=r
    assert len(z)==70000
    ids=np.array([int(r['run_id']) for r in data]);y=np.array([int(r['condition_label']) for r in data])
    fold=np.array([int(fmap[r['run_id']]['outer_test_fold']) for r in data]);group=np.array([r['workpiece_id'] for r in data])
    elig=np.array([r['score_status']=='OK' for r in data]);cond=np.array([r['condition'] for r in data]);P={}
    assert len(data)==len(set(ids))==5000
    for k in KEYS:
        rs=[z[(*k,str(i))] for i in ids]
        p=np.array([np.nan if not r['probability_empirical_prior'] else float(r['probability_empirical_prior']) for r in rs])
        q=np.array([np.nan if not r['probability_equal_prior'] else float(r['probability_equal_prior']) for r in rs])
        ok=np.isfinite(p);pi=np.array([float(r['training_changed_prior']) for r in rs])
        assert np.array_equal(ok,np.isfinite(q)) and np.all(~ok|elig)
        assert np.max(abs(q[ok]-p[ok]*(1-pi[ok])/(p[ok]*(1-pi[ok])+(1-p[ok])*pi[ok])))<1e-12
        assert all(int(r['outer_fold'])==o and r['score_status']==('OK' if ok[i] else data[i]['score_status']) for i,(r,o) in enumerate(zip(rs,fold)))
        P[k]=(p,q)
    common=np.logical_and.reduce([np.isfinite(p[0]) for p in P.values()]);assert common.sum()==4303
    return ids,y,fold,group,elig,cond,P,common
def main():
 name=sys.argv[1];prior=sys.argv[2];out=Path(sys.argv[3]);assert name in ('all_records','exclude_control_group','exclude_changed_control_group') and prior in ('empirical','equal')
 ids,y,fold,group,eligible,cond,P,common=load();out.mkdir(parents=True,exist_ok=False);eq=prior=='equal';t=time.monotonic()
 mask=np.ones(len(ids),bool) if name=='all_records' else np.array([not c.startswith('001') for c in cond]) if name=='exclude_control_group' else np.array([not(c.startswith('001') and v==1) for c,v in zip(cond,y)])
 rng=np.random.default_rng(20261231);draw=[]
 for o in range(3):
  a=np.flatnonzero(fold==o);groups,ix=np.unique(group[a],return_inverse=True);assert np.all(np.bincount(ix)==2)
  gd=rng.integers(0,len(groups),(2000,len(groups)));C=np.vstack([np.ones(len(groups),int),np.stack([np.bincount(v,minlength=len(groups)) for v in gd])])[:,ix];draw.append((a,C))
 point=[];aggs=[];rrows=[];cal=[];score=[];accs={};boot={};bootrows=[];inter=[]
 for key in KEYS:
  xall=P[key][int(eq)];mn=np.zeros((2001,4));ns=np.zeros(2001);validm=np.ones((2001,4),bool);rn=np.zeros((2001,len(COVER)));rd=np.zeros_like(rn);valid=np.ones_like(rn,dtype=bool);ac=np.zeros(len(COVER));er=ac.copy();req=ac.copy()
  for o,(a,C) in enumerate(draw):
   sa=mask[a];ca=sa&common[a];i=a[ca];counts=C[:,ca];full=C[:,sa].sum(1);x=xall[i];yy=y[i];ii=ids[i];n=counts.sum(1);M,W=metric(x,yy,counts,eq);validm&=np.isfinite(M);mn+=np.nan_to_num(M)*n[:,None];ns+=n;hard=x>=.5;e=hard!=yy
   base=dict(label_selection=name,observation=key[0],method=key[1],prior=prior,fold=o)
   q=dict(base,full=int(full[0]),common=int(n[0]),**dict(zip(METRICS[:4],M[0].tolist())))
   for c in (0,1):
    for b in (0,1):q[f'label_{c}_pred_{b}']=int(sum((yy==c)&(hard==b)))
    nf=int(sum(sa&(y[a]==c)));nc=int(sum(yy==c));score.append(dict(base,label=c,full=nf,eligible=int(sum(sa&eligible[a]&(y[a]==c))),scored=int(sum(sa&np.isfinite(xall[a])&(y[a]==c))),common=nc,fraction=int(sum(sa&np.isfinite(xall[a])&(y[a]==c)))/nf if nf else None))
   point.append(q)
   for b in range(10):
    z=(x>=b/10)&((x<(b+1)/10) if b!=9 else (x<=1));w=W[0,z];cal.append(dict(base,bin=b,count=int(z.sum()),weighted_mean_p=float(np.average(x[z],weights=w)) if len(w) and sum(w)>0 else None,weighted_positive_rate=float(np.average(yy[z],weights=w)) if len(w) and sum(w)>0 else None))
   for j,(den,cov) in enumerate(COVER):
    r,d,take,order,ok,k=risk(x,yy,ii,counts,W,full,den,cov);valid[:,j]&=ok;rn[:,j]+=np.nan_to_num(r);rd[:,j]+=np.nan_to_num(d)
    sel=order[take[0]>0] if ok[0] else np.array([],int);nacc=len(sel);nerr=int(e[sel].sum());ac[j]+=nacc;er[j]+=nerr;req[j]+=k[0]
    accs[(key,o,den,cov)]=set(map(int,ii[sel]));confidence=np.maximum(x,1-x);boundary=float(confidence[sel[-1]]) if nacc else None;tie=(confidence==boundary) if boundary is not None else np.zeros(len(x),bool)
    rr=dict(base,denominator=den,coverage=cov,requested=int(k[0]),attainable=bool(ok[0]),accepted=nacc,errors=nerr,weighted_risk=float(r[0]/d[0]) if ok[0] and d[0]>0 else None,full_coverage=nacc/full[0],common_coverage=nacc/n[0],boundary_confidence=boundary,tie_pool=int(tie.sum()),tie_accepted=int(tie[sel].sum()))
    for c0 in (0,1):
     nf=int(sum(sa&(y[a]==c0)));nc=int(sum(yy==c0));na=int(sum(yy[sel]==c0));rr.update({f'class_{c0}_accepted':na,f'class_{c0}_errors':int(sum((yy[sel]==c0)&e[sel])),f'class_{c0}_full':nf,f'class_{c0}_common':nc,f'class_{c0}_full_acceptance':na/nf if nf else None,f'class_{c0}_common_acceptance':na/nc if nc else None})
    rrows.append(rr)
  mm=np.where(validm,divide(mn,ns[:,None]),np.nan);rr=np.where(valid,divide(rn,rd),np.nan);boot[key]=np.column_stack([mm,rr]);aggs.append(dict(label_selection=name,observation=key[0],method=key[1],prior=prior,fold='weighted',common=int(ns[0]),**dict(zip(METRICS[:4],mm[0].tolist()))))
  # Pooled metrics use fold-specific equal-class weights.
  s=mask&common;x=xall[s];yy=y[s];w=np.ones(len(x))
  if eq:
   for o in range(3):
    f=fold[s]==o;yo=yy[f];N=len(yo);w[f]=np.where(yo==1,N/(2*sum(yo==1)),N/(2*sum(yo==0)))
  PM,_=metric(x,yy,np.ones((1,len(x)),int),False)
  if eq:
   # Weighted pooled metrics do not impose a second global balancing.
   order=np.argsort(x,kind='stable');xx=x[order];yo=yy[order];ww=w[order];start=np.r_[0,1+np.flatnonzero(np.diff(xx))]
   pos=np.add.reduceat(ww*(yo==1),start);neg=np.add.reduceat(ww*(yo==0),start);auc=(pos*(np.cumsum(neg)-.5*neg)).sum()/(pos.sum()*neg.sum())
   hp=x>=.5;ba=.5*(w[hp&(yy==1)].sum()/w[yy==1].sum()+w[~hp&(yy==0)].sum()/w[yy==0].sum());clip=np.clip(x,1e-15,1-1e-15);PM=np.array([[auc,ba,np.average((x-yy)**2,weights=w),np.average(-yy*np.log(clip)-(1-yy)*np.log1p(-clip),weights=w)]])
  aggs.append(dict(label_selection=name,observation=key[0],method=key[1],prior=prior,fold='pooled',common=len(x),**dict(zip(METRICS[:4],PM[0].tolist()))))
  for j,(den,cov) in enumerate(COVER):rrows.append(dict(label_selection=name,observation=key[0],method=key[1],prior=prior,fold='aggregate',denominator=den,coverage=cov,requested=int(req[j]),attainable=bool(valid[0,j]),accepted=int(ac[j]) if valid[0,j] else None,errors=int(er[j]) if valid[0,j] else None,weighted_risk=float(rr[0,j]) if np.isfinite(rr[0,j]) else None))
  print(name,prior,'|'.join(key),flush=True)
 pairs=[(a,b,'same_view') for v in ('total_duration','four_stage_duration') for a,b in itertools.combinations([(v,m) for m in METHODS],2)]+[(('four_stage_duration',m),('total_duration',m),'across_views') for m in METHODS]
 for a,b,ctype in pairs:
  diff=boot[a]-boot[b];base=dict(label_selection=name,prior=prior,comparison=ctype,first='|'.join(a),second='|'.join(b))
  for j,m in enumerate(METRICS):
   z=diff[1:,j];ok=np.isfinite(z);v=z[ok];bootrows.append(dict(base,metric=m,point_delta=float(diff[0,j]) if np.isfinite(diff[0,j]) else None,valid=int(ok.sum()),invalid=int(2000-ok.sum()),lower=float(np.quantile(v,.025)) if len(v) else None,upper=float(np.quantile(v,.975)) if len(v) else None))
  for o in range(3):
   for den,cov in COVER:
    a0=accs[(a,o,den,cov)];b0=accs[(b,o,den,cov)];inter.append(dict(base,fold=o,denominator=den,coverage=cov,first_accepted=len(a0),second_accepted=len(b0),intersection=len(a0&b0),union=len(a0|b0)))
 for f,r in [('FOLD_METRICS.csv',point),('AGGREGATE_METRICS.csv',aggs),('RISK_COVERAGE.csv',rrows),('SCORE_STATUS.csv',score),('CALIBRATION.csv',cal),('PAIRED_BOOTSTRAP.csv',bootrows),('ACCEPTANCE_INTERSECTIONS.csv',inter)]:write(out/f,r)
 su=dict(label_selection=name,prior=prior,source=int(mask.sum()),common=int(sum(mask&common)),bootstrap_reps=2000,bootstrap_seed=20261231,risk_rows=len(rrows),bootstrap_rows=len(bootrows),elapsed_s=time.monotonic()-t)
 (out/'SUMMARY.json').write_text(json.dumps(su,indent=2));(out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir()) if p.is_file()));print(su,flush=True)
if __name__=='__main__':
 if len(sys.argv)!=4:raise SystemExit('Usage: reproduce_grouped_statistics.py {all_records|exclude_control_group|exclude_changed_control_group} {empirical|equal} output_directory')
 main()
