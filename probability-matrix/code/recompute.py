"""Independent exact analytical reference for the single-topology matrix.
No candidate import; time-only observation and independent max of two services.
"""
from fractions import Fraction as F
import csv,gzip,json,collections,argparse
from pathlib import Path
ZERO=F(0)
def evalp(p,x):return sum(c*x**i for i,c in enumerate(p))
def integral(p,a,b):return sum(c*(b**(i+1)-a**(i+1))/(i+1) for i,c in enumerate(p))
def diff(p,q):return [x-y for x,y in zip(p,q)]
def add(p,q):return [x+y for x,y in zip(p,q)]
def scale(p,s):return [x*s for x in p]
def roots(p,a,b):
 if p[1]:
  x=-p[0]/p[1]
  if a<x<b:yield x
def conditional_pieces(a,law):
 mid=(a+5)/2; cuts=sorted({F(0),F(2),F(3),F(4),a,mid,F(5),F(7)})
 out=[]
 for lo,hi in zip(cuts,cuts[1:]):
  t=(lo+hi)/2
  normal=[F(-3,4),F(1,2)] if 2<t<3 else [F(1,2),ZERO] if 3<=t<4 else [ZERO,ZERO]
  if not a<t<5:fault=[ZERO,ZERO]
  elif law=='uniform':fault=[1/(5-a),ZERO]
  elif law=='decreasing_linear':fault=[10/(5-a)**2,-2/(5-a)**2]
  elif law=='two_level':fault=[F(3,2)/(5-a) if t<mid else F(1,2)/(5-a),ZERO]
  else:raise ValueError(law)
  out.append((lo,hi,normal,fault))
 assert sum(integral(p,lo,hi) for lo,hi,p,q in out)==1
 assert sum(integral(q,lo,hi) for lo,hi,p,q in out)==1
 return out
def cells(a,law,precision):
 pieces=conditional_pieces(a,law)
 if precision=='continuous':return pieces
 width=F(1,2) if precision=='half_second' else F(1)
 out=[]
 for i in range(int(7/width)):
  lo=i*width;hi=lo+width
  masses=[sum(integral(p[j],max(lo,p[0]),min(hi,p[1])) for p in pieces if max(lo,p[0])<min(hi,p[1])) for j in (2,3)]
  out.append((lo,hi,*masses))
 return out
def metrics(a,law,precision,pi,delta):
 pe=ga=ZERO
 for lo,hi,p,q in cells(a,law,precision):
  if precision!='continuous':
   w0,w1=p*pi,q*(1-pi);m=w0+w1;pe+=min(w0,w1)
   if min(w0,w1)<=delta*m:ga+=m
   continue
  w0,w1=scale(p,pi),scale(q,1-pi);mix=add(w0,w1)
  cuts=sorted({lo,hi,*roots(diff(w0,w1),lo,hi),*roots(diff(w0,scale(mix,delta)),lo,hi),*roots(diff(w1,scale(mix,delta)),lo,hi)})
  for l,u in zip(cuts,cuts[1:]):
   t=(l+u)/2;d0,d1=evalp(w0,t),evalp(w1,t)
   pe+=integral(w0 if d0<=d1 else w1,l,u)
   if min(d0,d1)<=delta*(d0+d1):ga+=integral(mix,l,u)
 return pe,ga
def check(root):
 with gzip.open(root/'data'/'diagnostic_decisions.csv.gz','rt') as f:rd=list(csv.DictReader(f))
 cache={};seen=set();counts=collections.Counter();equal=0
 for r in rd:
  key=(r['model_id'],r['observation'],r['pi0'],r['delta'])
  if key not in cache:cache[key]=metrics(F(r['fault_service_lower']),r['fault_service_density'],r['observation'],F(r['pi0']),F(r['delta']))
  pe,ga=cache[key]
  assert pe==F(r['bayes_error']) and ga==F(r['reliable_coverage']),r
  expected=int(pe<=F(r['epsilon']) and ga>=F(r['gamma_threshold']))
  assert int(r['verdict'])==expected and F(r['class_mass_H0'])+F(r['class_mass_H1'])==1
  assert F(r['class_mass_H0'])==F(r['normal_branch_weight'])/(F(r['normal_branch_weight'])+F(r['fault_branch_weight']))
  k=key+(r['epsilon'],r['gamma_threshold']);assert k not in seen;seen.add(k)
  counts[expected]+=1;equal+=int(pe==F(r['epsilon']) or ga==F(r['gamma_threshold']))
 assert len(rd)==76545 and len(cache)==8505 and len({r['model_id'] for r in rd})==189
 assert counts=={0:56625,1:19920} and equal==9594
 print(json.dumps({'models':189,'model_observation_groups':567,'risk_evaluations':len(cache),'decisions':len(rd),'verdict_counts':counts,'threshold_equalities':equal},sort_keys=True))
if __name__=='__main__':check(Path(__file__).resolve().parent.parent)
