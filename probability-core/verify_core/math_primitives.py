"""canonical mathematical contract independent exact arithmetic and small proof primitives, no candidate imports.

Contract: probability mass, pointwise density, conditional mass and signed range
are distinct types. Rational inputs are exact Fraction, int (not bool), or exact
integer/fraction/finite decimal strings. No permissive float conversion.
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction as F
from math import comb
import re

ZERO,ONE,HALF=F(0),F(1),F(1,2)
VERSION="p1-r0-math-primitives/v1"
MAX_DEGREE=64
MAX_SUBDIVISIONS=4096
RATIONAL_TEXT=re.compile(r"^[+-]?(?:[0-9]+(?:/[+-]?[0-9]+|\.[0-9]+)?|\.[0-9]+)$")

class PrimitiveError(ValueError):pass
class InconsistentProof(PrimitiveError):pass

def rat(x)->F:
    if isinstance(x,F):return x
    if type(x) is int:return F(x)
    if isinstance(x,str) and RATIONAL_TEXT.fullmatch(x):
        if "/" in x:
            a,b=x.split("/")
            if int(b)==0:raise PrimitiveError("zero denominator")
            return F(int(a),int(b))
        return F(x)
    raise PrimitiveError("exact rational integer/fraction/finite-decimal string required; floats and bools prohibited")

def rat_str(x)->str:
    x=rat(x)
    return str(x.numerator) if x.denominator==1 else f"{x.numerator}/{x.denominator}"

class IntervalKind(Enum):
    RATIONAL="signed_rational"
    MASS="probability_mass"
    DENSITY="pointwise_density"
    JOINT_DENSITY="joint_class_density"
    CONDITIONAL_DENSITY="conditional_density"
    CONDITIONAL="conditional_mass"
    WEIGHTED_MASS="prior_weighted_mass"
    WEIGHTED_DENSITY="prior_weighted_density"
    RISK="risk_mass"
    COVERAGE="reliable_mass"

@dataclass(frozen=True)
class Interval:
    lower:F
    upper:F
    kind:IntervalKind=IntervalKind.RATIONAL
    def __post_init__(self):
        lo,hi=rat(self.lower),rat(self.upper)
        if not isinstance(self.kind,IntervalKind):raise PrimitiveError("typed interval kind required")
        if lo>hi:raise InconsistentProof("lower > upper")
        if self.kind!=IntervalKind.RATIONAL and lo<0:raise InconsistentProof("negative nonnegative-type measure")
        if self.kind in (IntervalKind.MASS,IntervalKind.CONDITIONAL,IntervalKind.WEIGHTED_MASS,IntervalKind.COVERAGE) and hi>1:
            raise InconsistentProof("mass exceeds one")
        if self.kind==IntervalKind.RISK and hi>HALF:raise InconsistentProof("risk mass exceeds one half")
        object.__setattr__(self,"lower",lo);object.__setattr__(self,"upper",hi)
    @property
    def exact(self):return self.lower if self.lower==self.upper else None
    def pair(self):return self.lower,self.upper
    def contains(self,x):
        x=rat(x);return self.lower<=x<=self.upper

def signed(lo,hi):return Interval(lo,hi)
def mass(lo,hi):return Interval(lo,hi,IntervalKind.MASS)
def density(lo,hi):return Interval(lo,hi,IntervalKind.DENSITY)
def joint_density(lo,hi):return Interval(lo,hi,IntervalKind.JOINT_DENSITY)
def conditional_density(lo,hi):return Interval(lo,hi,IntervalKind.CONDITIONAL_DENSITY)
def weighted_mass(lo,hi):return Interval(lo,hi,IntervalKind.WEIGHTED_MASS)
def weighted_density(lo,hi):return Interval(lo,hi,IntervalKind.WEIGHTED_DENSITY)

def _require_interval(x):
    if not isinstance(x,Interval):raise PrimitiveError("Interval required")
    return x

def _typed(x,kind):
    _require_interval(x)
    if x.kind!=kind:raise PrimitiveError(f"{kind.value} required, got {x.kind.value}")
    return x

def add(a,b):
    _require_interval(a);_require_interval(b)
    return signed(a.lower+b.lower,a.upper+b.upper)
def sub(a,b):
    _require_interval(a);_require_interval(b)
    return signed(a.lower-b.upper,a.upper-b.lower)
def mul(a,b):
    _require_interval(a);_require_interval(b)
    v=[x*y for x in a.pair() for y in b.pair()]
    return signed(min(v),max(v))
def div(a,b):
    _require_interval(a);_require_interval(b)
    if b.lower<=0<=b.upper:raise PrimitiveError("interval division through a possible zero is undefined")
    return mul(a,signed(ONE/b.upper,ONE/b.lower))
def intersection(a,b):
    _require_interval(a);_require_interval(b)
    if a.kind!=b.kind:raise PrimitiveError("intersect equal interval types only")
    lo,hi=max(a.lower,b.lower),min(a.upper,b.upper)
    if lo>hi:return None
    return Interval(lo,hi,a.kind)

def sum_signed(xs):
    lo=hi=ZERO
    for x in xs:
        _require_interval(x);lo+=x.lower;hi+=x.upper
    return signed(lo,hi)

def priors(pi0,pi1):
    p0,p1=rat(pi0),rat(pi1)
    if min(p0,p1)<=0 or p0+p1!=1:raise PrimitiveError("strictly positive prior weights must sum to one")
    return p0,p1

@dataclass(frozen=True)
class NormalizationResult:
    status:str
    raw_joint:Interval
    class_mass:Interval
    conditional:Interval|None
    reason:str

def normalize(Qlo,Qhi,qlo,qhi)->NormalizationResult:
    """Q_h(B)/q_h for a proven observation subset B of class h.
    Caller supplies provenance that Q and q refer to the same underlying measure,
    and Q<=q. This routine enforces interval consistency, not that provenance.
    Explicit Q numerator, distinct from denominator and decision prior.
    """
    Q=mass(Qlo,Qhi);q=mass(qlo,qhi)
    if Q.lower>q.upper:raise InconsistentProof("joint mass lower exceeds class mass upper")
    if q.upper==0:return NormalizationResult("ZERO_CLASS",Q,q,None,"q=0; conditional undefined")
    if q.lower==0:return NormalizationResult("APPLICABILITY_UNRESOLVED",Q,q,None,"q may be zero; cannot authorize conditional normalization")
    # Q upper may be loose; Q<=q is a given subset constraint. Cap by 1.
    lo=Q.lower/q.upper
    hi=min(ONE,Q.upper/q.lower)
    if lo>hi:raise InconsistentProof("joint/class intervals incompatible")
    return NormalizationResult("CERTIFIED_INTERVAL",Q,q,Interval(lo,hi,IntervalKind.CONDITIONAL),"Q/q with reversed denominator endpoints and subset cap")

def normalize_intervals(Q,q):
    _typed(Q,IntervalKind.MASS);_typed(q,IntervalKind.MASS)
    return normalize(Q.lower,Q.upper,q.lower,q.upper)

def prior_weight(P,pi_i):
    _typed(P,IntervalKind.CONDITIONAL);p=rat(pi_i)
    if not ZERO<p<ONE:raise PrimitiveError("prior must be strictly between zero and one")
    return weighted_mass(p*P.lower,p*P.upper)

def normalize_density(Qlo,Qhi,qlo,qhi)->NormalizationResult:
    """Pointwise raw joint class density divided by class probability.
    Unlike discrete mass, pointwise conditional density may exceed one.
    The supplied density version/region and Q/q provenance remain external.
    """
    Q=joint_density(Qlo,Qhi);q=mass(qlo,qhi)
    if q.upper==0:return NormalizationResult("ZERO_CLASS",Q,q,None,"q=0; conditional density undefined")
    if q.lower==0:return NormalizationResult("APPLICABILITY_UNRESOLVED",Q,q,None,"q may be zero; conditional density not certified")
    return NormalizationResult("CERTIFIED_INTERVAL",Q,q,conditional_density(Q.lower/q.upper,Q.upper/q.lower),"pointwise Q density/q; no mass cap")

def normalize_density_intervals(Q,q):
    _typed(Q,IntervalKind.JOINT_DENSITY);_typed(q,IntervalKind.MASS)
    return normalize_density(Q.lower,Q.upper,q.lower,q.upper)

def density_prior_weight(Pdensity,pi_i):
    _typed(Pdensity,IntervalKind.CONDITIONAL_DENSITY);p=rat(pi_i)
    if not ZERO<p<ONE:raise PrimitiveError("prior must be strictly between zero and one")
    return weighted_density(p*Pdensity.lower,p*Pdensity.upper)

def risk_clip(raw,pi0,pi1):
    """Global certified risk interval may be intersected with 0<=Pe<=min(pi).
    This is a theorem-based intersection; contradictory lower must be rejected.
    """
    _require_interval(raw)
    if raw.kind not in (IntervalKind.RATIONAL,IntervalKind.RISK):raise PrimitiveError("risk clipping requires an integrated signed/risk interval, not density or other measure type")
    p0,p1=priors(pi0,pi1);cap=min(p0,p1)
    lo,hi=max(ZERO,raw.lower),min(cap,raw.upper)
    if lo>hi:raise InconsistentProof("risk enclosure contradicts theoretical prior cap")
    return Interval(lo,hi,IntervalKind.RISK)

def _cap_wmass(w,p):
    _typed(w,IntervalKind.WEIGHTED_MASS)
    if w.lower>p:raise InconsistentProof("weighted mass lower exceeds hypothesis prior")
    return weighted_mass(w.lower,min(w.upper,p))

@dataclass(frozen=True)
class CellRisk:
    interpretation:str
    pe:Interval
    coverage:Interval|None
    reliability:str

def discrete_cell_risk(w0,w1,pi0,pi1,delta):
    """Weighted joint cell mass for an actual discrete observation/atom.
    Reliability is the point observation posterior risk, not a histogram
    surrogate for a continuous observation.
    """
    p0,p1=priors(pi0,pi1);delta=rat(delta)
    if not ZERO<=delta<=HALF:raise PrimitiveError("delta must lie in [0,1/2]")
    w0,w1=_cap_wmass(w0,p0),_cap_wmass(w1,p1)
    lo,hi=min(w0.lower,w1.lower),min(w0.upper,w1.upper)
    mixlo,mixhi=w0.lower+w1.lower,w0.upper+w1.upper
    if mixlo>1:raise InconsistentProof("cell mixed mass exceeds one")
    mixhi=min(ONE,mixhi)
    # Use delta mixture ranges in safe direction. Equality is reliable.
    if mixhi==0:
        ga=Interval(ZERO,ZERO,IntervalKind.COVERAGE);state="ZERO_MASS"
    elif hi<=delta*mixlo:
        ga=Interval(mixlo,mixhi,IntervalKind.COVERAGE);state="RELIABLE"
    elif lo>delta*mixhi:
        ga=Interval(ZERO,ZERO,IntervalKind.COVERAGE);state="UNRELIABLE"
    else:
        ga=Interval(ZERO,mixhi,IntervalKind.COVERAGE);state="UNRESOLVED"
    return CellRisk("discrete_observation",risk_clip(signed(lo,hi),p0,p1),ga,state)

def continuous_bin_risk_upper(w0,w1,pi0,pi1):
    """Only total weighted bin masses known. Histogram ∫ min <= min ∫.
    Zero lower is deliberate; no pointwise reliability inferred from bin totals.
    """
    p0,p1=priors(pi0,pi1);w0,w1=_cap_wmass(w0,p0),_cap_wmass(w1,p1)
    return CellRisk("continuous_bin_without_pointwise_density",
        risk_clip(signed(ZERO,min(w0.upper,w1.upper)),p0,p1),None,"UNRESOLVED")

def continuous_density_box_risk(w0,w1,width,pi0,pi1):
    """Pointwise density enclosures on a measurable finite cell of given width.
    Unlike histogram upper-bound rule, min of density lower bounds is a
    justified integral lower bound. Proof of common cell coverage is external.
    """
    _typed(w0,IntervalKind.WEIGHTED_DENSITY);_typed(w1,IntervalKind.WEIGHTED_DENSITY)
    width=rat(width)
    if width<0:raise PrimitiveError("negative Lebesgue width")
    lo=min(w0.lower,w1.lower)*width;hi=min(w0.upper,w1.upper)*width
    return CellRisk("continuous_pointwise_density",risk_clip(signed(lo,hi),pi0,pi1),None,"UNRESOLVED")

def validate_q_complement(q0,q1):
    _typed(q0,IntervalKind.MASS);_typed(q1,IntervalKind.MASS)
    a=max(q0.lower,ONE-q1.upper);b=min(q0.upper,ONE-q1.lower)
    if a>b:raise InconsistentProof("q0+q1=1 impossible")
    return mass(a,b),mass(ONE-b,ONE-a)

def _poly(p):
    if not isinstance(p,(list,tuple)):raise PrimitiveError("power-basis coefficient sequence required")
    c=list(map(rat,p))
    if len(c)>MAX_DEGREE+1:raise PrimitiveError("degree exceeds explicit checker cap")
    if not c:c=[ZERO]
    while len(c)>1 and c[-1]==0:c.pop()
    return tuple(c)

def polynomial_eval(p,x):
    p=_poly(p);x=rat(x);v=ZERO
    for c in reversed(p):v=v*x+c
    return v

def polynomial_integral(p,a,b):
    p=_poly(p);a,b=rat(a),rat(b)
    # Oriented exact integral; reject no finite bound by rat.
    return sum((c*(b**(i+1)-a**(i+1))/F(i+1) for i,c in enumerate(p)),ZERO)

def affine_coefficients(p,lo,width):
    p=_poly(p);a,s=rat(lo),rat(width)
    return tuple(sum((p[i]*F(comb(i,k))*a**(i-k)*s**k for i in range(k,len(p))),ZERO)
                 for k in range(len(p)))

def bernstein_coefficients(p,a,b):
    """q(t)=p(a+(b-a)t), t∈[0,1]; q=Σ beta_k B_{n,k}.
    Valid exactly from power-to-Bernstein binomial relation.
    """
    a,b=rat(a),rat(b)
    if a>b:raise PrimitiveError("reversed range domain")
    if a==b:return (polynomial_eval(p,a),)
    q=affine_coefficients(p,a,b-a);n=len(q)-1
    return tuple(sum((q[j]*F(comb(k,j),comb(n,j)) for j in range(k+1)),ZERO) for k in range(n+1))

def bernstein_range(p,a,b,subdivisions=1):
    """Strict convex hull, optionally aggregate separate equal-width hulls.
    With dyadic refinement the Bernstein convex hull proof is nested.
    No floating results, endpoints-only extrema assumptions or fallback sentinels.
    """
    a,b=rat(a),rat(b);p=_poly(p)
    if a>b:raise PrimitiveError("reversed range domain")
    if type(subdivisions) is not int or not 1<=subdivisions<=MAX_SUBDIVISIONS:
        raise PrimitiveError("subdivision count out of bounded range")
    if a==b:return signed(polynomial_eval(p,a),polynomial_eval(p,a))
    lowers=[];uppers=[]
    for i in range(subdivisions):
        x=a+(b-a)*F(i,subdivisions);y=a+(b-a)*F(i+1,subdivisions)
        beta=bernstein_coefficients(p,x,y)
        lowers.append(min(beta));uppers.append(max(beta))
    return signed(min(lowers),max(uppers))

def interval_horner_range(p,a,b,subdivisions=1):
    """Independent direct interval Horner using exact interval operations.
    Repeated variables cause conservatism but cannot exclude true values.
    """
    p=_poly(p);a,b=rat(a),rat(b)
    if a>b:raise PrimitiveError("reversed range domain")
    if type(subdivisions) is not int or not 1<=subdivisions<=MAX_SUBDIVISIONS:
        raise PrimitiveError("subdivision count out of bounded range")
    if a==b:return signed(polynomial_eval(p,a),polynomial_eval(p,a))
    out=[]
    for i in range(subdivisions):
        x=signed(a+(b-a)*F(i,subdivisions),a+(b-a)*F(i+1,subdivisions))
        v=signed(ZERO,ZERO)
        for c in reversed(p):v=add(mul(v,x),signed(c,c))
        out.append(v)
    return signed(min(v.lower for v in out),max(v.upper for v in out))

def polynomial_range(p,a,b,subdivisions=1):
    """Intersection of two separately rigorous rational bounds."""
    v=intersection(bernstein_range(p,a,b,subdivisions),interval_horner_range(p,a,b,subdivisions))
    if v is None:raise InconsistentProof("independent polynomial ranges cannot have empty intersection")
    return v

def affine_box_range(constant,coefficients,box):
    c=rat(constant)
    if len(coefficients)!=len(box):raise PrimitiveError("dimension mismatch")
    lo=hi=c
    for k,x in zip(coefficients,box):
        k=rat(k);_require_interval(x)
        a,b=k*x.lower,k*x.upper
        lo+=min(a,b);hi+=max(a,b)
    return signed(lo,hi)

# Conventional old primitive names, but no type-erasing two-argument normalization.
p_eval=polynomial_eval
p_integral=polynomial_integral
