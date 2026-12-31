"""Independent C5 verifier arithmetic.
Constructs a distribution of signed *shift coefficients* by recurrence,
rather than enumerating subsets. The recurrence comes from n repeated
integrations of a uniform kernel, eliminating duplicated shift knots.
No call to the subject's mass, interval-union or CDF routines.
"""
from fractions import Fraction as F
from collections import defaultdict
from math import factorial,prod
from functools import lru_cache

def merge(rows):
    out=[]
    for a,b in sorted(rows):
        if not out or a>out[-1][1]:out.append([a,b])
        elif b>out[-1][1]:out[-1][1]=b
    return tuple(map(tuple,out))
def cross(a,b):
    # Independent interval intersection of ordered lists by endpoint sweep.
    out=[]
    for l,r in a:
        for s,t in b:
            if max(l,s)<=min(r,t):out.append((max(l,s),min(r,t)))
    return merge(out)

@lru_cache(None)
def mass(prefix,tail,bands):
    low=sum((x[0] for x in tail),F(0));wide=[b-a for a,b in tail if b>a]
    a,b=prefix
    intervals=merge((max(l-b,low),min(r-a,low+sum(wide,F(0)))) for l,r in bands if l-b<=low+sum(wide,F(0)) and r-a>=low)
    if not intervals:return F(0)
    if not wide:return F(1)
    intervals=tuple((l,r) for l,r in intervals if l<r)
    if not intervals:return F(0)
    if intervals==((low,low+sum(wide,F(0))),):return F(1)
    # Independent resource ceiling; a deliberately unresolved bound is
    # represented by a safe trivial 1, never a fabricated exact value.
    knots={F(0):1}
    for w in wide:
        if len(knots)>131072:return F(1)
        k=defaultdict(int)
        for t,coef in knots.items():k[t]+=coef;k[t+w]-=coef
        knots={t:v for t,v in k.items() if v}
    n=len(wide);normal=factorial(n)*prod(wide)
    def cdf(x):
        return sum((coef*(x-low-t)**n for t,coef in knots.items() if x-low>t),F(0))/normal
    result=sum((cdf(r)-cdf(l) for l,r in intervals),F(0))
    if not 0<=result<=1:raise ValueError('CDF')
    return result
def verify_caps(leaves,subject):
    groups=defaultdict(lambda:[[],[]])
    for x in leaves:groups[x.word][x.class_id].append(x.completion)
    bands={w:cross(merge(s[0]),merge(s[1])) for w,s in groups.items()}
    if {w:b for w,b in bands.items() if b}!=subject['common']:raise ValueError('common projection differs')
    upper=[F(0),F(0)];checks=0;fallback=0
    for x in leaves:
        a=cross((x.completion,),bands[x.word])
        if not a:continue
        u=mass(x.prefix,x.tail,a) if x.tail else F(1)
        upper[x.class_id]=max(upper[x.class_id],u);checks+=1
    # Subject may have a tighter work cap; a more conservative subject
    # remains sound. Never accept claimed narrower bound than independent one.
    if any(a>b for a,b in zip(upper,subject['upper'])):raise ValueError('mass upper not conservative')
    return dict(independent_upper=tuple(upper),overlap_leaf_checks=checks)
