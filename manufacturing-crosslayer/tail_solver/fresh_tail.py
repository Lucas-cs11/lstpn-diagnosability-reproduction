"""Exact rational arithmetic for a *certified* independent serial uniform tail.

This module does not certify a path, observation, prior, applicability or
physical safety. The caller/checker must establish those facts separately.
It provides a bound conditional on each disjoint, class-fixed prefix,
not a complete C0–C7 solver or a replacement for projection.
"""
from fractions import Fraction as F
from itertools import combinations
from math import factorial, prod

def interval(x):
    if len(x)!=2 or any(type(v) is not F for v in x) or x[0]>x[1]:
        raise ValueError("closed rational interval required")
    return tuple(x)

def union(xs):
    out=[]
    for a,b in sorted(map(interval,xs)):
        if out and a<=out[-1][1]:
            out[-1]=(out[-1][0],max(b,out[-1][1]))
        else:
            out.append((a,b))
    return tuple(out)

def uniform_sum_mass(tails,bands,*,max_terms=4096):
    """Probability inside a union of closed bands; exact or safe upper bound.

    A zero-width uniform interval represents a deterministic shift.
    If the subset-sum work budget cannot certify the probability, return
    the safe upper value 1 (unless support itself excludes all bands).
    """
    tails=tuple(map(interval,tails)); bands=union(bands)
    if type(max_terms) is not int or max_terms<0:
        raise ValueError("invalid subset budget")
    start=sum((a for a,b in tails),F(0))
    widths=tuple(b-a for a,b in tails if b>a)
    end=start+sum(widths,F(0))
    bands=union((max(a,start),min(b,end)) for a,b in bands if b>=start and a<=end)
    if not bands:return F(0),True
    if not widths:return F(1),True
    # Continuous sum: point contacts have zero probability.
    bands=tuple((a,b) for a,b in bands if a<b)
    if not bands:return F(0),True
    if bands==((start,end),):return F(1),True
    # Each endpoint requires every one of 2**n subset terms.
    n=len(widths)
    if n>=max_terms.bit_length() or 2*len(bands)*(1<<n)>max_terms:
        return F(1),False
    denom=factorial(n)*prod(widths)
    terms=[((-1)**k,sum(w,F(0))) for k in range(n+1) for w in combinations(widths,k)]
    def cdf(x):
        if x<=start:return F(0)
        if x>=end:return F(1)
        y=x-start
        return sum((sgn*max(F(0),y-shift)**n for sgn,shift in terms),F(0))/denom
    m=sum((cdf(b)-cdf(a) for a,b in bands),F(0))
    if not 0<=m<=1:raise ArithmeticError("CDF failed rational probability invariant")
    return m,True

def prefix_bound(prefix,tails,common_bands,*,max_terms=4096):
    """For X in prefix, T=X+sum(tails), bound P(T belongs to common_bands).
    CDF exactness concerns the enclosing event, not the target probability.
    """
    a,b=interval(prefix)
    return uniform_sum_mass(tails,[(l-b,r-a) for l,r in union(common_bands)],max_terms=max_terms)
