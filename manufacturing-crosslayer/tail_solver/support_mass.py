"""C4/C5 support-mass arithmetic for a checked, complete support forest.
The input is not itself a proof: checker must reconstruct every leaf,
fault class, observation, and independently fresh suffix from canonical input.
This module is intentionally unable to issue formal C6/C7 decisions.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from collections import defaultdict
from functools import lru_cache
from fresh_tail import union,interval,prefix_bound

@dataclass(frozen=True)
class Leaf:
    path: tuple[str,...]
    class_id: int
    word: tuple[str,...]
    completion: tuple[F,F]
    prefix: tuple[F,F]|None
    tail: tuple[tuple[F,F],...]
    def __post_init__(self):
        if self.class_id not in (0,1) or type(self.class_id) is not int:
            raise ValueError('class')
        if not isinstance(self.path,tuple) or any(not isinstance(s,str) for s in self.path):raise ValueError('path')
        if not isinstance(self.word,tuple) or any(not isinstance(s,str) for s in self.word):raise ValueError('word')
        interval(self.completion)
        if self.prefix is None and self.tail:raise ValueError('unbound suffix')
        if self.prefix is not None:
            interval(self.prefix)
            for t in self.tail:interval(t)
            if not self.tail:raise ValueError('empty suffix')
            plo,phi=self.prefix
            outer=(plo+sum((a for a,b in self.tail),F(0)),phi+sum((b for a,b in self.tail),F(0)))
            if not outer[0]<=self.completion[0]<=self.completion[1]<=outer[1]:
                raise ValueError('completion outside prefix+tail support')
def intersects(a,b):
    # O(n+m) sorted, merged disjoint interval lists
    i=j=0; out=[]
    while i<len(a) and j<len(b):
        l=max(a[i][0],b[j][0]);h=min(a[i][1],b[j][1])
        if l<=h:out.append((l,h))
        if a[i][1]<b[j][1]:i+=1
        elif a[i][1]>b[j][1]:j+=1
        else:i+=1;j+=1
    return union(out)
def get_caps(leaves,*,max_terms=4096):
    """Conditional mass upper bounds; complete independently checked support only.
    The max is safe over class-fixed mutually exclusive prefix events. Any
    overlapping leaf without an eligible independent suffix contributes one.
    """
    groups=defaultdict(lambda:[[],[]]); keys=set()
    for x in leaves:
        if type(x) is not Leaf:raise TypeError('typed leaf required')
        k=(x.class_id,x.path)
        if k in keys:raise ValueError('duplicate classified path')
        keys.add(k);groups[x.word][x.class_id].append(x.completion)
    common={w:intersects(union(sets[0]),union(sets[1])) for w,sets in groups.items()}
    @lru_cache(None)
    def cached_bound(pref,tail,band):return prefix_bound(pref,tail,band,max_terms=max_terms)
    cap=[F(0),F(0)]; count=[0,0]; fallback=[0,0]; covered=[0,0]
    for x in leaves:
        cl=x.class_id
        count[cl]+=1
        band=intersects((x.completion,),common[x.word])
        if not band:continue
        if not x.tail:
            u=F(1);fallback[cl]+=1
        else:
            # Use entire common band, not a claimed path-conditioned
            # narrower prefix interval inferred using future conditional events.
            u,exact=cached_bound(x.prefix,x.tail,band)
            if not exact:fallback[cl]+=1
            else:covered[cl]+=1
        cap[cl]=max(cap[cl],u)
    return {'upper':tuple(cap),'class_leaf_count':tuple(count),'common':{w:b for w,b in common.items() if b},'fallback':tuple(fallback),'tail_covered':tuple(covered)}

def risk_bounds(pi0,pi1,delta,u0,u1):
    for v in (pi0,pi1,delta,u0,u1):
        if type(v)is not F or not 0<=v<=1:raise ValueError('exact probabilities')
    if pi0+pi1!=1 or min(pi0,pi1)<=0 or not 0<delta<F(1,2):raise ValueError('spec')
    upper=min(pi0*u0,pi1*u1)
    return (F(0),upper),(max(F(0),1-pi0*u0-pi1*u1,1-upper/delta),F(1))
