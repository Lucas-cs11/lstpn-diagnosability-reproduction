"""Exact rational probability mass over 0, 1 or 2 original sample coordinates.

Producer uses bounded interval clipping, half-plane polygon clipping and
exact simplex polynomial integration. Independent verifier uses a different
vertical-sweep decomposition and direct univariate antiderivatives.

No history weights, posterior normalization, risks, or probability verdicts
are computed here. Every result is relative to the supplied original product
laws and full region constraints, not merely a projection.
"""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import product, combinations
from math import comb, factorial
from collections.abc import Mapping
from core.contracts import Affine, Constraint, DistributionKind, DistributionLaw, evidence_sha

VERSION='r2-exact-lowdim/v1'
EXACT='EXACT'
UNSUPPORTED='UNSUPPORTED'
UNKNOWN='UNKNOWN'
DEFAULT_PIECES=4096
DEFAULT_WORK=250000
MAX_PIECES=100000
MAX_WORK=5000000

@dataclass(frozen=True)
class ExactMassResult:
    status: str
    lower: F
    upper: F
    certificate: tuple
    reason: str
    max_pieces: int
    max_work: int
    work: int
    @property
    def mass(self):
        if self.status != EXACT: raise ValueError('nonexact result')
        return self.lower

class _Stop(Exception):
    def __init__(self,status,reason):
        self.status=status;self.reason=reason

class _Budget:
    def __init__(self,n):self.limit=n;self.work=0
    def spend(self,n=1):
        self.work+=n
        if self.work>self.limit:raise _Stop(UNKNOWN,'RATIONAL_OPERATION_BUDGET_EXHAUSTED')

def _inputs(variables,laws,constraints,max_pieces,max_work):
    if type(variables) not in (tuple,list):raise TypeError('ordered variables required')
    variables=tuple(variables)
    if any(type(v) is not str or not v or v.strip()!=v for v in variables) or len(set(variables))!=len(variables):
        raise ValueError('invalid or duplicate sample coordinate')
    if isinstance(laws,Mapping):
        if set(laws)!=set(variables):raise ValueError('law keys must equal original sample variables')
        laws=tuple(laws[v] for v in variables)
    else:
        if type(laws) not in (tuple,list):raise TypeError('ordered laws or exact variable map required')
        laws=tuple(laws)
    if len(laws)!=len(variables) or any(type(l) is not DistributionLaw for l in laws):
        raise TypeError('frozen DistributionLaw required for every variable')
    constraints=tuple(constraints)
    if any(type(c) is not Constraint for c in constraints):
        raise TypeError('frozen Constraint required')
    if any(not c.affine.variables<=set(variables) for c in constraints):
        raise ValueError('constraint references undeclared original sample')
    if type(max_pieces) is not int or not 1<=max_pieces<=MAX_PIECES:raise ValueError('invalid max_pieces')
    if type(max_work) is not int or not 1<=max_work<=MAX_WORK:raise ValueError('invalid max_work')
    return variables,laws,constraints

def _trim(p):
    q=list(p)
    while len(q)>1 and q[-1]==0:q.pop()
    return tuple(q)

def _eval(p,x):
    r=F(0)
    for a in reversed(p):r=r*x+a
    return r

def _int(p,a,b):
    return sum((c*(b**(i+1)-a**(i+1))/(i+1) for i,c in enumerate(p)),F(0))

def _bernstein(p,a,b,budget):
    n=len(p)-1;w=b-a
    budget.spend((n+1)**2*2)
    # Convert f(a+w*u) in monomial u, then to Bernstein basis.
    power=[sum((p[i]*comb(i,k)*a**(i-k)*w**k for i in range(k,n+1)),F(0)) for k in range(n+1)]
    return tuple(sum((power[k]*F(comb(j,k),comb(n,k)) for k in range(j+1)),F(0)) for j in range(n+1))

def _law_pieces(law):
    if law.kind is DistributionKind.UNIFORM:
        return ((law.lo,law.hi,(F(1)/(law.hi-law.lo),)),)
    if law.kind is DistributionKind.POLYNOMIAL:
        return tuple((p.support.lo,p.support.hi,_trim(p.coefficients)) for p in law.pieces)
    raise _Stop(UNSUPPORTED,'EXPONENTIAL_EXACT_MASS_NOT_IN_FINITE_POLYNOMIAL_CLASS')

def _prove_law(pieces,max_pieces,budget):
    # Prove nonnegative by covering the entire original support with exact
    # Bernstein-positive subintervals. Inability to prove is not acceptance.
    cert=[];count=0
    for a,b,p in pieces:
        pending=[(a,b)]
        while pending:
            l,h=pending.pop();count+=1;budget.spend(len(p)*3)
            if count>max_pieces:raise _Stop(UNKNOWN,'NONNEGATIVITY_PROOF_BUDGET_EXHAUSTED')
            m=(l+h)/2
            if min(_eval(p,l),_eval(p,m),_eval(p,h))<0:
                raise _Stop(UNKNOWN,'INVALID_NEGATIVE_DENSITY_WITNESS')
            coefficients=_bernstein(p,l,h,budget)
            if min(coefficients)>=0:
                cert.append((l,h,coefficients));continue
            if max(coefficients)<0:
                raise _Stop(UNKNOWN,'INVALID_NEGATIVE_DENSITY')
            pending.append((m,h));pending.append((l,m))
    budget.spend(sum(len(p) for _,_,p in pieces))
    if sum((_int(p,a,b) for a,b,p in pieces),F(0))!=1:
        raise _Stop(UNKNOWN,'INVALID_DENSITY_MASS')
    return tuple(cert)

def _rows(variables,constraints):
    return tuple((c.affine.offset,tuple(dict(c.affine.terms).get(v,F(0)) for v in variables),c.relation) for c in constraints)

def _constant_satisfied(c,rel):
    return c<=0 if rel=='<=' else c<0 if rel=='<' else c==0

def _split_rows(rows):
    actual=[]
    for c,co,rel in rows:
        if not any(co):
            if not _constant_satisfied(c,rel):return False,()
        elif rel=='==':
            # An affine hyperplane of a nonzero linear form is null under
            # independent absolutely continuous bounded input distributions.
            return False,()
        else:actual.append((c,co,rel))
    return True,tuple(actual)

def _clip_interval(lo,hi,rows):
    for c,(v,),rel in rows:
        if v>0:hi=min(hi,-c/v)
        elif v<0:lo=max(lo,-c/v)
        # all constant rows were handled before clipping.
    return lo,hi

def _unique_polygon(points):
    out=[]
    for p in points:
        if not out or out[-1]!=p:out.append(p)
    if len(out)>1 and out[0]==out[-1]:out.pop()
    return tuple(out)

def _clip_polygon(poly,row,budget):
    if not poly:return ()
    c,(a,b),rel=row
    def value(p):return c+a*p[0]+b*p[1]
    out=[]
    for i,p in enumerate(poly):
        q=poly[(i+1)%len(poly)]
        fp=value(p);fq=value(q);budget.spend(1)
        if fp<=0:out.append(p)
        if (fp>0)!=(fq>0):
            t=fp/(fp-fq)
            out.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
    return _unique_polygon(out)

def _bivar_multiply(a,b,budget):
    budget.spend(len(a)*len(b))
    out={}
    for (i,j),v in a.items():
        for (k,l),w in b.items():
            ij=(i+k,j+l);out[ij]=out.get(ij,F(0))+v*w
    return {k:v for k,v in out.items() if v}

def _bivar_compose(p,a,b,c,budget):
    # p(a+b*u+c*v) by exact multivariate Horner, not sampled quadrature.
    lin={(i,j):v for (i,j),v in [((0,0),a),((1,0),b),((0,1),c)] if v}
    out={}
    for coeff in reversed(p):
        out=_bivar_multiply(out,lin,budget)
        if coeff:
            out[(0,0)]=out.get((0,0),F(0))+coeff
            if out[(0,0)]==0:del out[(0,0)]
    return out

def _triangle_int(p,q,a,b,c,budget):
    dx1=b[0]-a[0];dy1=b[1]-a[1];dx2=c[0]-a[0];dy2=c[1]-a[1]
    determinant=abs(dx1*dy2-dx2*dy1)
    if determinant==0:return F(0)
    pp=_bivar_compose(p,a[0],dx1,dx2,budget)
    qq=_bivar_compose(q,a[1],dy1,dy2,budget)
    poly=_bivar_multiply(pp,qq,budget);budget.spend(len(poly))
    # Integral over standard simplex u>=0,v>=0,u+v<=1.
    return determinant*sum((v*F(factorial(i)*factorial(j),factorial(i+j+2)) for (i,j),v in poly.items()),F(0))

def _polygon_int(p,q,poly,budget):
    if len(poly)<3:return F(0),()
    a=poly[0]
    contributions=tuple(_triangle_int(p,q,a,b,c,budget) for b,c in zip(poly[1:-1],poly[2:]))
    return sum(contributions,F(0)),contributions

def integrate_exact(variables,laws,constraints,*,max_pieces=DEFAULT_PIECES,max_work=DEFAULT_WORK):
    """Return an exact mass or an explicitly nonaffirmative status.

    UNKNOWN/UNSUPPORTED carry the vacuous [0,1] convention only; they are
    NOT accepted as independently certified mathematical claims. Consumers
    must not promote an unverified density or source-law precondition.
    """
    vv,ll,cc=_inputs(variables,laws,constraints,max_pieces,max_work)
    key=evidence_sha((VERSION,vv,ll,cc))
    budget=_Budget(max_work)
    def result(status,lo,hi,certificate=(),reason=''):
        return ExactMassResult(status,lo,hi,certificate,reason,max_pieces,max_work,budget.work)
    try:
        if len(vv)>2:raise _Stop(UNSUPPORTED,'DIMENSION_EXCEEDS_EXACT_LOW_DIM_CLASS')
        pieces=tuple(_law_pieces(law) for law in ll)
        law_proofs=tuple(_prove_law(ps,max_pieces,budget) for ps in pieces)
        rows=_rows(vv,cc)
        all_valid,rows=_split_rows(rows)
        if not all_valid:return result(EXACT,F(0),F(0),(VERSION,key,'NULL_REGION',law_proofs))
        if not vv:return result(EXACT,F(1),F(1),(VERSION,key,'ZERO_DIMENSION',law_proofs))
        count=1
        for ps in pieces:count*=len(ps)
        if count>max_pieces:raise _Stop(UNKNOWN,'PIECE_PRODUCT_BUDGET_EXHAUSTED')
        cert=[];total=F(0)
        for box in product(*pieces):
            budget.spend(len(rows)+1)
            if len(vv)==1:
                a,b,p=box[0];l,h=_clip_interval(a,b,rows)
                budget.spend(len(p))
                m=F(0) if l>=h else _int(p,l,h)
                cert.append((box,(l,h),m))
            else:
                a,b,p=box[0];l,h,q=box[1]
                poly=((a,l),(b,l),(b,h),(a,h))
                for row in rows:
                    poly=_clip_polygon(poly,row,budget)
                    if not poly:break
                m,terms=_polygon_int(p,q,poly,budget)
                cert.append((box,poly,terms,m))
            if m<0:raise _Stop(UNKNOWN,'NEGATIVE_INTEGRAL')
            total+=m
        if not 0<=total<=1:raise _Stop(UNKNOWN,'INCONSISTENT_PRODUCT_MASS')
        return result(EXACT,total,total,(VERSION,key,'INTERVAL_OR_POLYGON_SIMPLEX',law_proofs,tuple(cert)))
    except _Stop as e:
        return result(e.status,F(0),F(1),(VERSION,key,'NONAFFIRMATIVE'),e.reason)

# -------- Independent integration: do not use the polygon producer --------

def _univar_add(p,q):
    return _trim(tuple((p[i] if i<len(p) else F(0))+(q[i] if i<len(q) else F(0)) for i in range(max(len(p),len(q)))))

def _univar_mul(p,q,budget):
    budget.spend(len(p)*len(q))
    result=[F(0)]*(len(p)+len(q)-1)
    for i,u in enumerate(p):
        for j,v in enumerate(q):result[i+j]+=u*v
    return _trim(result)

def _univar_compose(p,intercept,slope,budget):
    r=(F(0),)
    for v in reversed(p):
        r=_univar_add(_univar_mul(r,(intercept,slope),budget),(v,))
    return r

def _linevalue(line,x):return line[0]+line[1]*x

def _sweep_one_dim(piece,rows,budget):
    a,b,p=piece;cuts={a,b}
    for const,(co,),rel in rows:
        if co:
            z=-const/co
            if a<z<b:cuts.add(z)
    xs=sorted(cuts);total=F(0)
    for l,h in zip(xs,xs[1:]):
        m=(l+h)/2;budget.spend(len(rows)+len(p))
        if all(_constant_satisfied(c+x[0]*m,rel) for c,x,rel in rows):total+=_int(p,l,h)
    return total

def _sweep_two_dim(px,py,rows,budget):
    xl,xh,p=px;yl,yh,q=py
    lower=[(yl,F(0))];upper=[(yh,F(0))]
    for z,(a,b),rel in rows:
        if b>0:upper.append((-z/b,-a/b))
        elif b<0:lower.append((-z/b,-a/b))
        elif a>0:xh=min(xh,-z/a)
        elif a<0:xl=max(xl,-z/a)
    if xh<=xl:return F(0)
    # Every possible change of active top/bottom line or interval feasibility
    # occurs at one of these exact intersections.
    cuts={xl,xh}
    for (a,b),(c,d) in combinations(lower+upper,2):
        budget.spend()
        if b!=d:
            z=(c-a)/(b-d)
            if xl<z<xh:cuts.add(z)
    cuts=sorted(cuts);total=F(0)
    # G_y: antiderivative of y coordinate polynomial.
    primitive=(F(0),)+tuple(v/F(j+1) for j,v in enumerate(q))
    for a,b in zip(cuts,cuts[1:]):
        m=(a+b)/2;budget.spend(len(lower)+len(upper))
        l=max(lower,key=lambda line:_linevalue(line,m));h=min(upper,key=lambda line:_linevalue(line,m))
        if _linevalue(l,m)>=_linevalue(h,m):continue
        upper_antideriv=_univar_compose(primitive,h[0],h[1],budget)
        lower_antideriv=_univar_compose(primitive,l[0],l[1],budget)
        integrand=_univar_mul(p,_univar_add(upper_antideriv,tuple(-x for x in lower_antideriv)),budget)
        budget.spend(len(integrand))
        total+=_int(integrand,a,b)
    return total

def independent_mass(variables,laws,constraints,*,max_pieces=DEFAULT_PIECES,max_work=MAX_WORK):
    """Return exact independent mass (or raise on unproved/unsupported scope)."""
    vv,ll,cc=_inputs(variables,laws,constraints,max_pieces,max_work)
    if len(vv)>2:raise _Stop(UNSUPPORTED,'DIMENSION_EXCEEDS_EXACT_LOW_DIM_CLASS')
    budget=_Budget(max_work);pieces=tuple(_law_pieces(law) for law in ll)
    for ps in pieces:_prove_law(ps,max_pieces,budget)
    # Independently evaluate constant and nontrivial equality constraints.
    rows=[]
    for c in cc:
        coeff=tuple(dict(c.affine.terms).get(v,F(0)) for v in vv)
        if not any(coeff):
            if not _constant_satisfied(c.affine.offset,c.relation):return F(0)
        else:
            if c.relation=='==':return F(0)
            rows.append((c.affine.offset,coeff,c.relation))
    if not vv:return F(1)
    count=1
    for ps in pieces:count*=len(ps)
    if count>max_pieces:raise _Stop(UNKNOWN,'PIECE_PRODUCT_BUDGET_EXHAUSTED')
    values=[]
    for box in product(*pieces):
        budget.spend(len(rows)+1)
        values.append(_sweep_one_dim(box[0],rows,budget) if len(vv)==1 else _sweep_two_dim(box[0],box[1],rows,budget))
    if any(v<0 for v in values) or not 0<=sum(values,F(0))<=1:
        raise _Stop(UNKNOWN,'INDEPENDENT_INCONSISTENT_PRODUCT_MASS')
    return sum(values,F(0))

def verify_exact(variables,laws,constraints,result):
    """Verify exact input-bound producer certificate and independent mass.

    False for every nonaffirmative status. Re-running the producer only
    verifies certificate binding; the independent line-sweep calculation is
    mandatory and does not call the polygon, triangle or clipping functions.
    """
    try:
        if type(result) is not ExactMassResult or result.status!=EXACT:return False
        if type(result.lower) is not F or type(result.upper) is not F or result.lower!=result.upper:return False
        # Freeze iterators once; never pass an exhausted constraint iterator.
        vv,ll,cc=_inputs(variables,laws,constraints,result.max_pieces,result.max_work)
        regenerated=integrate_exact(vv,ll,cc,max_pieces=result.max_pieces,max_work=result.max_work)
        if regenerated!=result:return False
        independently_computed=independent_mass(vv,ll,cc,max_pieces=result.max_pieces,max_work=MAX_WORK)
        return independently_computed==result.lower
    except (TypeError,ValueError,ArithmeticError,_Stop):
        return False
