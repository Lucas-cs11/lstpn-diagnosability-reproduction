"""observation projection and risk mathematical risk/coverage aggregation; no formal diagnosis or source truth claim.

Raw JOINT class densities/masses, each with independently proven source and
observation partitions, are normalized by the raw class probabilities before
applying strictly positive decision priors. Unknown mass is never normalized
through zero and never counted separately for both classes. A density-cell
mass is not a pointwise density.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from collections import deque
from core.contracts import (Applicability, Interval, ObservationUnit, UnitKind,
                            evidence_sha)
from verify_core.math_primitives import bernstein_range, polynomial_eval, polynomial_integral
import re

Z,O,H=F(0),F(1),F(1,2)
class RiskError(ValueError):
    pass
def ck(x,msg):
    if not x: raise RiskError(msg)
def iv(a,b=None):
    return Interval(F(a),F(a if b is None else b))
def addi(a,b): return iv(a.lo+b.lo,a.hi+b.hi)
def sumi(xs):
    ls=hs=Z
    for x in xs:ls+=x.lo;hs+=x.hi
    return iv(ls,hs)
def sect(a,b):
    l,h=max(a.lo,b.lo),min(a.hi,b.hi)
    ck(l<=h,'contradictory enclosures')
    return iv(l,h)
def contract_i(i, mass=False):
    ck(type(i) is Interval and Z<=i.lo<=i.hi and (not mass or i.hi<=O),'invalid interval')
    return i
def refs(x):
    ck(type(x) is tuple and bool(x) and len(set(x))==len(x) and
       all(type(r) is str and re.fullmatch('[0-9a-f]{64}',r) for r in x),'invalid source refs')

@dataclass(frozen=True)
class DensityCell:
    unit: ObservationUnit
    raw0: tuple
    raw1: tuple
    proof_refs: tuple
@dataclass(frozen=True)
class BoundDensityCell:
    unit: ObservationUnit
    raw0: Interval
    raw1: Interval
    proof_refs: tuple
    mass0: Interval|None=None
    mass1: Interval|None=None
@dataclass(frozen=True)
class MassCell:
    unit: ObservationUnit
    raw0: Interval
    raw1: Interval
    proof_refs: tuple
@dataclass(frozen=True)
class RiskPart:
    unit: ObservationUnit
    parent_unit: ObservationUnit
    pe: Interval
    gamma: Interval
    mix: Interval
    state: str
    proof_refs: tuple
    @property
    def sha(self):return evidence_sha(self)
@dataclass(frozen=True)
class RiskResult:
    q0: Interval
    q1: Interval
    applicability: Applicability
    pe: Interval|None
    gamma: Interval|None
    unresolved: Interval
    unresolved_weight_upper: F
    parts: tuple
    used_splits: int
    max_splits: int
    root_budget: int
    source_sha: str
    status: str
    reason: str
    reliable: tuple
    unreliable: tuple
    unknown: tuple

def trim(a):
    a=list(a)
    if not a:return (Z,)
    while len(a)>1 and a[-1]==0:a.pop()
    return tuple(a)
def poly(p):
    ck(type(p) is tuple and 1<=len(p)<=65 and all(type(c) is F for c in p),
       'exact rational polynomial degree <=64 required')
    return trim(p)
def padd(a,b):
    return trim([(a[i] if i<len(a) else Z)+(b[i] if i<len(b) else Z)
                 for i in range(max(len(a),len(b)))])
def scale(a,s):return trim([v*s for v in a])
def sub(a,b):return padd(a,scale(b,-1))
def mul(a,b):
    v=[Z]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b):v[i+j]+=x*y
    return trim(v)
def deriv(a):
    return trim([x*i for i,x in enumerate(a) if i])
def divmodp(a,b):
    ck(b!=(Z,),'zero polynomial divisor')
    a=trim(a);q=[Z]*max(1,len(a)-len(b)+1)
    while a!=(Z,) and len(a)>=len(b):
        k=len(a)-len(b);x=a[-1]/b[-1];q[k]+=x
        a=sub(a,(Z,)*k+scale(b,x))
    return trim(q),a
def divp(a,b):
    q,r=divmodp(a,b);ck(r==(Z,),'nonexact polynomial division');return q
def monic(a):return scale(a,O/a[-1]) if a!=(Z,) else a
def gcdp(a,b):
    while b!=(Z,):a,b=b,divmodp(a,b)[1]
    return monic(a)
def ev(p,x):return polynomial_eval(p,x)
def integ(p,a,b):return polynomial_integral(p,a,b)
def sign(x):return (x>0)-(x<0)

@lru_cache(maxsize=4096)
def sfactor(p):
    """Yun square-free decomposition, exact over Q; factors checked on return."""
    if len(p)==1:return ()
    pm=monic(p);c=gcdp(pm,deriv(pm));w=divp(pm,c);i=1;res=[]
    while len(w)>1:
        y=gcdp(w,c);f=divp(w,y)
        if len(f)>1:res.append((f,i))
        w=y;c=divp(c,y);i+=1
        ck(i<=len(p),'squarefree loop')
    total=(O,)
    for fac,k in res:
        ck(gcdp(fac,deriv(fac))==(O,), 'squarefree factor verification')
        for _ in range(k):total=mul(total,fac)
    ck(total==pm,'squarefree product verification')
    return tuple(res)

@lru_cache(maxsize=8192)
def open_roots(p,a,b):
    """Exact Sturm count of distinct roots strictly inside (a,b)."""
    ck(a<b and p!=(Z,),'Sturm domain')
    if len(p)==1:return 0
    p=divp(p,gcdp(p,deriv(p)))
    for endpoint in (a,b):
        if ev(p,endpoint)==0:p=divp(p,(-endpoint,O))
    if len(p)==1:return 0
    seq=[p,deriv(p)]
    while seq[-1]!=(Z,):
        rem=divmodp(seq[-2],seq[-1])[1]
        if rem==(Z,):break
        seq.append(scale(rem,-1))
    def variation(x):
        ss=[s for u in seq if (s:=sign(ev(u,x)))!=0]
        return sum(i!=j for i,j in zip(ss,ss[1:]))
    n=variation(a)-variation(b)
    ck(0<=n<=len(p)-1,'invalid Sturm count')
    return n

def sign_kind(p,a,b):
    """Positive/negative except a finite null set, or mixed, or zero.
    Exact test uses parity of multiplicity; even roots cannot change sign.
    """
    if p==(Z,):return 'ZERO'
    if len(p)==1:return 'POS' if p[0]>0 else 'NEG'
    # Convex-hull certificate fast path.
    hull=bernstein_range(p,a,b)
    if hull.lower>=0:return 'POS'
    if hull.upper<=0:return 'NEG'
    if any(k%2 and open_roots(fac,a,b) for fac,k in sfactor(p)):
        return 'MIXED'
    # No odd root in open interval: any non-root rational sample gives sign.
    for j in range(1,len(p)+1):
        x=a+(b-a)*F(j,len(p)+1);v=ev(p,x)
        if v:return 'POS' if v>0 else 'NEG'
    raise RiskError('nonzero polynomial has too many roots')

@lru_cache(maxsize=4096)
def propose_rational_roots(p):
    """Optional exact-algebra accelerator; all proposed roots checked directly.
    Missed roots affect refinement efficiency only, never the soundness test.
    """
    if len(p)==2:return (-p[0]/p[1],)
    if len(p)<2 or len(p)>17 or max(max(abs(x.numerator).bit_length(),x.denominator.bit_length()) for x in p)>2048:
        return ()
    try:
        import sympy as sy
        x=sy.Symbol('x')
        q=sy.Poly.from_list([sy.Rational(v.numerator,v.denominator) for v in reversed(p)],x)
        rr=tuple(F(int(r.p),int(r.q)) for r in q.ground_roots())
        ck(all(ev(p,r)==0 for r in rr),'false rational root proposal')
        return tuple(sorted(set(rr)))
    except ImportError:
        return ()

def raw_mass(c):
    if type(c) is DensityCell:
        p0,p1=poly(c.raw0),poly(c.raw1);a,b=c.unit.lo,c.unit.hi
        ck(all(sign_kind(p,a,b) in ('ZERO','POS') for p in (p0,p1)),'negative raw density')
        return tuple(contract_i(iv(integ(p,a,b)),True) for p in (p0,p1))
    if type(c) is BoundDensityCell:
        width=c.unit.hi-c.unit.lo
        def m(d,provided):
            contract_i(d)
            a,b=d.lo*width,min(O,d.hi*width)
            ck(a<=b,'density mass lower exceeds one')
            r=iv(a,b)
            return sect(r,contract_i(provided,True)) if provided is not None else r
        return m(c.raw0,c.mass0),m(c.raw1,c.mass1)
    return contract_i(c.raw0,True),contract_i(c.raw1,True)

def validate(q0,q1,priors,delta,cells,atoms,u,max_splits,root_budget):
    contract_i(q0,True);contract_i(q1,True);contract_i(u,True)
    ck(type(priors) is tuple and len(priors)==2 and all(type(x) is F and x>0 for x in priors) and sum(priors)==1,'positive exact priors sum one')
    ck(type(delta) is F and 0<delta<H,'delta strictly between zero and one half')
    ck(type(cells) is tuple and type(atoms) is tuple,'immutable cell tuples')
    ck(type(max_splits) is int and max_splits>=0 and type(root_budget) is int and root_budget>=0,'integer budgets')
    allc=cells+atoms;seen=set();intervals={};bins={}
    ck(all(type(c) in (DensityCell,BoundDensityCell,MassCell) for c in cells) and
       all(type(c) is MassCell for c in atoms),'cell types')
    for c in allc:
        ck(type(c.unit) is ObservationUnit and c.unit not in seen,'duplicate/invalid observation unit')
        refs(c.proof_refs);seen.add(c.unit);u0=c.unit
        if type(c) in (DensityCell,BoundDensityCell):
            ck(u0.kind is UnitKind.DENSITY_INTERVAL,'density requires temporal interval')
        if u0.kind in (UnitKind.BIN,UnitKind.DENSITY_INTERVAL):
            k=(u0.word,u0.mark)
            intervals.setdefault(k,[]).append((u0.lo,u0.hi,u0.kind))
        if u0.kind is UnitKind.ATOM:
            bins.setdefault((u0.word,u0.mark),[]).append(u0.value)
    for k,v in intervals.items():
        v=sorted(v,key=lambda p:(p[0],p[1],p[2].value))
        ck(len({x[2] for x in v})==1,'mixed continuous and binned observation')
        ck(all(a[1]<=b[0] for a,b in zip(v,v[1:])),'overlapping observation cells')
        if v[0][2] is UnitKind.BIN:
            ck(not bins.get(k),'discrete bins and exact time atoms cannot share observation channel')
    mm=tuple(raw_mass(c) for c in allc)
    M0=sumi(x[0] for x in mm);M1=sumi(x[1] for x in mm)
    u=sect(u,iv(max(Z,O-M0.hi-M1.hi),min(O,O-M0.lo-M1.lo)))
    q0=sect(q0,iv(max(Z,O-q1.hi,M0.lo,O-M1.hi-u.hi),
                  min(O,O-q1.lo,M0.hi+u.hi,O-M1.lo)))
    q1=iv(O-q0.hi,O-q0.lo)
    app=(Applicability.ZERO_CLASS if q0.hi==0 or q1.hi==0 else
         Applicability.UNKNOWN if q0.lo==0 or q1.lo==0 else Applicability.POSITIVE)
    return allc,mm,q0,q1,u,app

def mweight(m,q,pi):
    return iv(m.lo*pi/q.hi,min(pi,m.hi*pi/q.lo))
def dweight(d,q,pi):
    return iv(d.lo*pi/q.hi,d.hi*pi/q.lo)
def mix_interval(a,b):
    return iv(a.lo+b.lo,min(O,a.hi+b.hi))
def pointwise(a,b,delta):
    """a,b pointwise weighted enclosures, not cell averages."""
    if a.hi+b.hi==0:return 'ZERO_MASS'
    if (O-delta)*a.hi<=delta*b.lo or (O-delta)*b.hi<=delta*a.lo:return 'RELIABLE'
    if (O-delta)*a.lo>delta*b.hi and (O-delta)*b.lo>delta*a.hi:return 'UNRELIABLE'
    return 'UNRESOLVED'
def coverage(state,mix):
    if state=='RELIABLE':return mix
    if state in ('UNRELIABLE','ZERO_MASS'):return iv(0)
    return iv(0,mix.hi)
def subunit(u,a,b):
    return ObservationUnit(UnitKind.DENSITY_INTERVAL,word=u.word,lo=a,hi=b,mark=u.mark)

def polynomials(c,q0,q1,priors,delta):
    p0,p1=poly(c.raw0),poly(c.raw1)
    lo0,hi0=scale(p0,priors[0]/q0.hi),scale(p0,priors[0]/q0.lo)
    lo1,hi1=scale(p1,priors[1]/q1.hi),scale(p1,priors[1]/q1.lo)
    # Sufficient reliable and unreliable inequalities under uncertain q.
    R0=sub(scale(hi0,O-delta),scale(lo1,delta))
    R1=sub(scale(hi1,O-delta),scale(lo0,delta))
    U0=sub(scale(lo0,O-delta),scale(hi1,delta))
    U1=sub(scale(lo1,O-delta),scale(hi0,delta))
    cl,ch=sub(lo0,lo1),sub(hi0,hi1)
    return (lo0,hi0,lo1,hi1),(cl,ch,R0,R1,U0,U1)

def min_integral(p,q,diff,a,b,lower):
    s=sign_kind(diff,a,b)
    if s in ('NEG','ZERO'):return integ(p,a,b)
    if s=='POS':return integ(q,a,b)
    if lower:
        # A valid lower pointwise envelope, exact integrated width.
        L=min(bernstein_range(p,a,b).lower,bernstein_range(q,a,b).lower)
        return max(Z,L)*(b-a)
    return min(integ(p,a,b),integ(q,a,b))

def exact_part(c,a,b,q0,q1,priors,delta):
    (l0,h0,l1,h1),test=polynomials(c,q0,q1,priors,delta)
    cl,ch,r0,r1,u0,u1=test
    mmlo=integ(l0,a,b)+integ(l1,a,b)
    mmhi=integ(h0,a,b)+integ(h1,a,b)
    mix=iv(mmlo,min(O,mmhi))
    if mmhi==0:state='ZERO_MASS'
    elif any(sign_kind(r,a,b) in ('NEG','ZERO') for r in (r0,r1)):state='RELIABLE'
    elif all(sign_kind(u,a,b)=='POS' for u in (u0,u1)):state='UNRELIABLE'
    else:state='UNRESOLVED'
    pe=iv(min_integral(l0,l1,cl,a,b,True),min_integral(h0,h1,ch,a,b,False))
    return RiskPart(subunit(c.unit,a,b),c.unit,pe,coverage(state,mix),mix,state,c.proof_refs)

def other_part(c,masses,q0,q1,priors,delta):
    m0,m1=masses
    w0,w1=mweight(m0,q0,priors[0]),mweight(m1,q1,priors[1])
    mix=mix_interval(w0,w1)
    if c.unit.kind is not UnitKind.DENSITY_INTERVAL:
        state=pointwise(w0,w1,delta)
        pe=iv(min(w0.lo,w1.lo),min(w0.hi,w1.hi))
    elif type(c) is BoundDensityCell:
        d0=dweight(c.raw0,q0,priors[0]);d1=dweight(c.raw1,q1,priors[1])
        width=c.unit.hi-c.unit.lo
        state=pointwise(d0,d1,delta)
        pe=iv(min(d0.lo,d1.lo)*width,min(min(d0.hi,d1.hi)*width,w0.hi,w1.hi))
    else:
        state='ZERO_MASS' if mix.hi==0 else 'UNRESOLVED'
        pe=iv(0,min(w0.hi,w1.hi))
    return RiskPart(c.unit,c.unit,pe,coverage(state,mix),mix,state,c.proof_refs)

def finish(q0,q1,app,u,parts,priors,delta,used,max_splits,root_budget,src):
    if app is not Applicability.POSITIVE:
        return RiskResult(q0,q1,app,None,None,u,Z,(),0,max_splits,root_budget,src,
                          'NOT_APPLICABLE','class denominator zero or not proved positive',(),(),())
    cap=min(priors)
    # A shared residual pool, counted ONCE. Monotone min plus L1 residual
    # perturbation: min(a+x,b+y) <= min(a,b)+x+y.
    uw=min(O,u.hi*max(priors[0]/q0.lo,priors[1]/q1.lo))
    pep=sumi(p.pe for p in parts)
    pe=sect(iv(pep.lo,pep.hi+uw),iv(0,cap))
    # Universal relations remain valid for the full observation measure even
    # if unresolved mass overlaps existing cells and changes reliability.
    global_g=iv(max(Z,O-pe.hi/delta),min(O,(H-pe.lo)/(H-delta)))
    if uw>0:
        gamma=global_g
        rel=bad=()
        unknown=tuple(p.sha for p in parts)
    else:
        g=sumi(p.gamma for p in parts)
        gamma=sect(global_g,sect(g,iv(0,1)))
        rel=tuple(p.sha for p in parts if p.state=='RELIABLE')
        bad=tuple(p.sha for p in parts if p.state=='UNRELIABLE')
        unknown=tuple(p.sha for p in parts if p.state=='UNRESOLVED')
    exact=pe.lo==pe.hi and gamma.lo==gamma.hi
    return RiskResult(q0,q1,app,pe,gamma,u,uw,parts,used,max_splits,root_budget,src,
                      'EXACT' if exact else 'BOUNDED',
                      'mathematical bounds from supplied independently checked measures',
                      rel,bad,unknown)

def evaluate_risk(q0,q1,priors,delta,cells,atoms,unresolved,*,max_splits=128,root_budget=128):
    source=evidence_sha((q0,q1,priors,delta,cells,atoms,unresolved,max_splits,root_budget))
    C,mm,q0,q1,u,app=validate(q0,q1,priors,delta,cells,atoms,unresolved,max_splits,root_budget)
    if app is not Applicability.POSITIVE:
        return finish(q0,q1,app,u,(),priors,delta,0,max_splits,root_budget,source)
    parts=[];used=attempts=0
    for c,masses in zip(C,mm):
        if type(c) is not DensityCell:
            parts.append(other_part(c,masses,q0,q1,priors,delta));continue
        _,test=polynomials(c,q0,q1,priors,delta)
        proposals=set()
        for p in test:
            if attempts>=root_budget:break
            if len(p)>1 and sign_kind(p,c.unit.lo,c.unit.hi)=='MIXED':
                attempts+=1;proposals.update(r for r in propose_rational_roots(p)
                                             if c.unit.lo<r<c.unit.hi)
        todo=deque([(c.unit.lo,c.unit.hi)])
        local=[]
        while todo:
            a,b=todo.popleft()
            pp=exact_part(c,a,b,q0,q1,priors,delta)
            # Split only if a test genuinely switches sign. Uncertainty from
            # class mass intervals alone should not exhaust subdivisions.
            mix=any(sign_kind(p,a,b)=='MIXED' for p in test)
            if mix and used<max_splits:
                mid=(a+b)/2
                roots=[r for r in proposals if a<r<b]
                cut=min(roots,key=lambda r:(abs(r-mid),r)) if roots else mid
                todo.extend(((a,cut),(cut,b)));used+=1
            else:local.append(pp)
        parts.extend(sorted(local,key=lambda x:x.unit.lo))
    return finish(q0,q1,app,u,tuple(parts),priors,delta,used,max_splits,root_budget,source)

def _check_aggregate(result,q0,q1,app,u,replayed,priors,delta,splits,max_splits,root_budget,source):
    """Separate aggregate checker: no constructor/evaluator call or split search."""
    common=(result.q0,result.q1,result.applicability,result.unresolved,
            result.max_splits,result.root_budget,result.source_sha)
    ck(common==(q0,q1,app,u,max_splits,root_budget,source),'risk context mismatch')
    if app is not Applicability.POSITIVE:
        return (result.pe is None and result.gamma is None and
                result.unresolved_weight_upper==0 and result.parts==() and
                result.used_splits==0 and result.status=='NOT_APPLICABLE' and
                result.reason=='class denominator zero or not proved positive' and
                result.reliable==result.unreliable==result.unknown==())
    ck(result.parts==tuple(replayed) and result.used_splits==splits,
       'local part or split ledger mismatch')
    residual=min(O,max(u.hi*priors[0]/q0.lo,u.hi*priors[1]/q1.lo))
    ck(result.unresolved_weight_upper==residual,'wrong residual pool')
    p_lo=sum((x.pe.lo for x in replayed),Z)
    p_hi=min(min(priors),residual+sum((x.pe.hi for x in replayed),Z))
    ck(0<=p_lo<=p_hi,'replayed risk interval inconsistent')
    ck(result.pe==iv(p_lo,p_hi),'risk aggregate mismatch')
    g_lo=max(Z,O-p_hi/delta)
    g_hi=min(O,(H-p_lo)/(H-delta))
    if residual==0:
        g_lo=max(g_lo,sum((x.gamma.lo for x in replayed),Z))
        g_hi=min(g_hi,sum((x.gamma.hi for x in replayed),Z))
    ck(g_lo<=g_hi and result.gamma==iv(g_lo,g_hi),'coverage aggregate mismatch')
    rel,bad,unknown=[],[],[]
    for x in replayed:
        if residual>0 or x.state=='UNRESOLVED':unknown.append(x.sha)
        elif x.state=='RELIABLE':rel.append(x.sha)
        elif x.state=='UNRELIABLE':bad.append(x.sha)
        else:ck(x.state=='ZERO_MASS','unsupported state')
    ck((result.reliable,result.unreliable,result.unknown)==tuple(map(tuple,(rel,bad,unknown))),
       'reliability proof refs mismatch')
    return (result.status==('EXACT' if p_lo==p_hi and g_lo==g_hi else 'BOUNDED')
            and result.reason=='mathematical bounds from supplied independently checked measures')

def verify_risk_result(q0,q1,priors,delta,cells,atoms,unresolved,result,*,max_splits=128,root_budget=128):
    """Replay the evidence partition, independently of producer split choices.

    Local inequalities and polynomial sign/integration primitives are exact.
    Verify disjoint cover of every supplied cell and global conservation;
    recompute all certificate fields, never trust a producer's totals.
    Original model-to-density proofs remain the caller's responsibility.
    """
    try:
        ck(type(result) is RiskResult,'typed risk result')
        source=evidence_sha((q0,q1,priors,delta,cells,atoms,unresolved,max_splits,root_budget))
        C,mm,q0,q1,u,app=validate(q0,q1,priors,delta,cells,atoms,unresolved,max_splits,root_budget)
        if app is not Applicability.POSITIVE:
            return _check_aggregate(result,q0,q1,app,u,(),priors,delta,0,max_splits,root_budget,source)
        by={c.unit:[] for c in C}
        for p in result.parts:
            ck(type(p) is RiskPart and p.parent_unit in by,'unexpected risk cell')
            by[p.parent_unit].append(p)
        replay=[];splits=0
        for c,masses in zip(C,mm):
            rr=by[c.unit];ck(bool(rr),'missing original risk cell')
            if type(c) is DensityCell:
                rr.sort(key=lambda p:p.unit.lo)
                ck(rr[0].unit.lo==c.unit.lo and rr[-1].unit.hi==c.unit.hi and
                   all(p.unit.kind is UnitKind.DENSITY_INTERVAL and
                       p.unit.word==c.unit.word and p.unit.mark==c.unit.mark
                       for p in rr) and all(a.unit.hi==b.unit.lo for a,b in zip(rr,rr[1:])),
                   'subcell partition is not exact disjoint cover')
                splits+=len(rr)-1
                ck(splits<=max_splits,'global split budget exceeded')
                replay.extend(exact_part(c,p.unit.lo,p.unit.hi,q0,q1,priors,delta) for p in rr)
            else:
                ck(len(rr)==1,'not a subdividable exact polynomial cell')
                replay.append(other_part(c,masses,q0,q1,priors,delta))
        return _check_aggregate(result,q0,q1,app,u,tuple(replay),priors,delta,splits,max_splits,root_budget,source)
    except (RiskError,ValueError,TypeError,AttributeError,ZeroDivisionError,KeyError):
        return False
