"""Exact affine projection for a total ordering of identically uniform samples.

No model names, hard-coded clock count, or historical answer lookup. Every
guard is either redundant on the common support or an order comparison.
Strict/non-strict order boundaries of independent continuous samples are null.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import permutations
from math import factorial,comb
from core.contracts import Affine, Constraint, DistributionKind, DistributionLaw, evidence_sha

@dataclass(frozen=True)
class RankPiece:
    lo:F; hi:F; coefficients:tuple
@dataclass(frozen=True)
class RankProjection:
    status:str; pieces:tuple; atoms:tuple; mass:F|None
    input_sha:str; order:tuple; reason:str

def _mul(p,q):
    v=[F(0)]*(len(p)+len(q)-1)
    for i,x in enumerate(p):
        for j,y in enumerate(q):v[i+j]+=x*y
    return tuple(v)
def _pow(p,n):
    ans=(F(1),)
    for i in range(n):ans=_mul(ans,p)
    return ans

def project_rank(variables,laws,constraints,affine):
    vs=tuple(variables);ls=tuple(laws);cs=tuple(constraints)
    sha=evidence_sha((vs,ls,cs,affine))
    def refuse(r):return RankProjection('UNSUPPORTED',(),(),None,sha,(),r)
    n=len(vs)
    if not 2<=n<=7 or len(set(vs))!=n or len(ls)!=n or type(affine) is not Affine or len(affine.terms)!=1:return refuse('rank scope')
    if any(type(l) is not DistributionLaw or l.kind is not DistributionKind.UNIFORM or l!=ls[0] for l in ls):return refuse('identical finite uniform laws required')
    lo,hi=ls[0].lo,ls[0].hi
    p,c=affine.terms[0]
    if p not in vs:return refuse('foreign coordinate')
    edges={x:set() for x in vs}
    for g in cs:
        if type(g) is not Constraint or not g.affine.variables<=set(vs):return refuse('invalid guard')
        a=g.affine
        if g.relation=='==':
            if a.terms or a.offset!=0:return refuse('nontrivial equality outside rank scope')
            continue
        top=a.offset+sum(max(k*lo,k*hi) for _,k in a.terms)
        if top<=0 and (a.terms or g.relation=='<=' or top<0):continue
        if a.offset!=0 or len(a.terms)!=2:return refuse('non-order guard')
        (u,x),(v,y)=a.terms
        if x!=-y:return refuse('non-order coefficients')
        if x>0:edges[u].add(v)
        else:edges[v].add(u)
    order=[];remaining=set(vs)
    while remaining:
        roots=[u for u in remaining if not any(u in edges[v] for v in remaining)]
        if len(roots)!=1:return refuse('not a unique total order')
        u=roots[0];order.append(u);remaining.remove(u)
    r=order.index(p);s=n-r-1
    x=( -affine.offset/c,F(1)/c )
    left=(x[0]-lo,x[1]);right=(hi-x[0],-x[1])
    den=F(factorial(r)*factorial(s))*(hi-lo)**n*abs(c)
    coeff=tuple(v/den for v in _mul(_pow(left,r),_pow(right,s)))
    a,b=sorted((affine.offset+c*lo,affine.offset+c*hi))
    return RankProjection('EXACT',(RankPiece(a,b,coeff),),(),F(1,factorial(n)),sha,tuple(order),'total order simplex volume')

def verify_rank(variables,laws,constraints,affine,result):
    """Different check: enumerate order chambers, identify the sole legal chamber,
    then match its degree-limited polynomial at n distinct points and integrate.
    """
    try:
        vs=tuple(variables);ls=tuple(laws);cs=tuple(constraints);n=len(vs)
        if type(result) is not RankProjection or result.status!='EXACT' or result.atoms or not 2<=n<=7 or len(set(vs))!=n or len(ls)!=n:return False
        if result.input_sha!=evidence_sha((vs,ls,cs,affine)) or len(affine.terms)!=1:return False
        if any(l.kind is not DistributionKind.UNIFORM or (l.lo,l.hi)!=(ls[0].lo,ls[0].hi) for l in ls):return False
        L,U=ls[0].lo,ls[0].hi;p,c=affine.terms[0]
        # Independent domain restriction: each nonconstant guard either
        # redundant via extrema at the box vertices, or pairwise comparison.
        for g in cs:
            a=g.affine
            if not a.variables<=set(vs):return False
            if g.relation=='==':
                if a.terms or a.offset:return False
            else:
                top=max(a.offset+sum(k*(U if mask>>i&1 else L) for i,(_,k) in enumerate(a.terms)) for mask in range(1<<len(a.terms)))
                if top<=0 and (a.terms or g.relation=='<=' or top<0):continue
                if a.offset or len(a.terms)!=2 or sum(k for _,k in a.terms)!=0:return False
        good=[]
        for seq in permutations(vs):
            d={v:L+(U-L)*F(i+1,n+1) for i,v in enumerate(seq)}
            def holds(g):
                z=g.affine.offset+sum(k*d[v] for v,k in g.affine.terms)
                return z==0 if g.relation=='==' else (z<0 if g.relation=='<' else z<=0)
            if all(holds(g) for g in cs):good.append(seq)
            if len(good)>1:return False
        if good!=[result.order] or len(result.pieces)!=1 or p not in vs:return False
        z=result.pieces[0];a,b=sorted((affine.offset+c*L,affine.offset+c*U))
        if (z.lo,z.hi)!=(a,b) or len(z.coefficients)>n or not z.coefficients:return False
        r=good[0].index(p);s=n-r-1
        for k in range(n):
            t=a+(b-a)*F(k+1,n+1);x=(t-affine.offset)/c
            ref=(x-L)**r*(U-x)**s/(F(factorial(r)*factorial(s))*(U-L)**n*abs(c))
            if sum(co*t**i for i,co in enumerate(z.coefficients))!=ref:return False
        m=sum(co*(b**(i+1)-a**(i+1))/F(i+1) for i,co in enumerate(z.coefficients))
        return m==result.mass==F(1,factorial(n))
    except Exception:return False
