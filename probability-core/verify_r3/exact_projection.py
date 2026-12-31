"""Exact (unnormalized, unweighted) affine pushforward for finite polynomial product laws.

Density coefficients are in ascending powers of absolute observation time;
values at endpoints are irrelevant to the Lebesgue density. Atoms are separate.
Producer: polygon clipping + change of variables + symbolic slice integration.
Verifier: independent original-coordinate vertices + rational CDF tests using
the independently implemented path-probability mass original-coordinate line-sweep mass oracle.
"""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
from math import comb
from itertools import product, combinations
from core.contracts import Affine, Constraint, evidence_sha
from verify_r2 import exact_mass as E

VERSION='r3-exact-projection/v1'
EXACT='EXACT'; UNKNOWN='UNKNOWN'; UNSUPPORTED='UNSUPPORTED'
@dataclass(frozen=True)
class ProjectionPiece:
    lo:F
    hi:F
    coefficients:tuple[F,...]
    def __post_init__(self):
        if type(self.lo) is not F or type(self.hi) is not F or self.lo>=self.hi:
            raise ValueError('invalid rational density interval')
        if type(self.coefficients) is not tuple or not self.coefficients or any(type(x) is not F for x in self.coefficients) or self.coefficients[-1]==0:
            raise ValueError('invalid canonical polynomial')
    def mass(self):return E._int(self.coefficients,self.lo,self.hi)

@dataclass(frozen=True)
class ExactProjectionResult:
    status:str
    pieces:tuple[ProjectionPiece,...]
    atoms:tuple[tuple[F,F],...]
    mass:F|None
    certificate:tuple
    reason:str
    max_pieces:int
    max_work:int
    work:int

def _input(variables,laws,constraints,affine,max_pieces,max_work):
    vv,ll,cc=E._inputs(variables,laws,constraints,max_pieces,max_work)
    if type(affine) is not Affine or not affine.variables<=set(vv):
        raise ValueError('frozen affine map on original sample coordinates required')
    return vv,ll,cc

def _polyadd(a,b):
    return E._univar_add(a,b)

def _polyscale(a,v):
    return tuple(x*v for x in a)

def _boxrows(box):
    n=len(box);out=[]
    for i,(lo,hi,_) in enumerate(box):
        basis=tuple(F(1) if j==i else F(0) for j in range(n))
        out.extend(((lo,tuple(-x for x in basis),'<='),
                    (-hi,basis,'<=')))
    return tuple(out)

def _slice_polynomial(poly,lo,hi,jacobian,budget):
    """Integrate sum Aij*T^i*V^j over linear V bounds."""
    out=(F(0),)
    for (i,j),v in poly.items():
        n=j+1
        budget.spend(2*(n+1))
        powers=lambda line: tuple(F(comb(n,k))*line[0]**(n-k)*line[1]**k for k in range(n+1))
        difference=_polyadd(powers(hi),_polyscale(powers(lo),F(-1)))
        out=_polyadd(out,(F(0),)*i+_polyscale(difference,v*jacobian/n))
    return E._trim(out)

def _project_one(box,rows,affine,co,budget):
    a,b,p=box[0];l,h=E._clip_interval(a,b,rows)
    if l>=h:return (),('CLIPPED_INTERVAL',l,h)
    alpha=co[0];offset=affine.offset
    low,high=sorted((offset+alpha*l,offset+alpha*h))
    density=E._univar_compose(p,-offset/alpha,F(1)/alpha,budget)
    density=_polyscale(density,F(1)/abs(alpha))
    return ((low, high, density),),('CLIPPED_INTERVAL',l,h,'JACOBIAN',F(1)/abs(alpha))

def _project_two(box,rows,affine,co,budget):
    a,b,p=box[0];c,d,q=box[1]
    vertices=((a,c),(b,c),(b,d),(a,d))
    for row in rows:
        vertices=E._clip_polygon(vertices,row,budget)
        if not vertices:break
    cuts=sorted({affine.offset+co[0]*x+co[1]*y for x,y in vertices})
    i=0 if co[0] else 1;j=1-i
    alpha,beta=co[i],co[j]
    jacobian=F(1)/abs(alpha)
    if len(cuts)<2:
        return (),('POLYGON',vertices,'ELIMINATED',i,'JACOBIAN',jacobian)
    # x_i = (T-offset-beta*x_j)/alpha. Both original polynomials are
    # expanded in (T, x_j). Every transformed original support and
    # region inequality becomes a linear lower/upper line or T-only row.
    p_i=box[i][2];p_j=box[j][2]
    pp=E._bivar_compose(p_i,-affine.offset/alpha,F(1)/alpha,-beta/alpha,budget)
    qq={(0,k):v for k,v in enumerate(p_j) if v}
    polynomial=E._bivar_multiply(pp,qq,budget)
    lower=[];upper=[];timeonly=[]
    for z,coeff,rel in rows+_boxrows(box):
        A=coeff[i];B=coeff[j]
        z-=A*affine.offset/alpha
        t=A/alpha;v=B-A*beta/alpha
        if v>0:upper.append((-z/v,-t/v))
        elif v<0:lower.append((-z/v,-t/v))
        else:timeonly.append((z,t))
    assert lower and upper
    out=[];proof=[]
    for l,h in zip(cuts,cuts[1:]):
        m=(l+h)/2
        budget.spend(len(lower)+len(upper)+len(timeonly))
        if any(z+t*m>0 for z,t in timeonly):continue
        low=max(lower,key=lambda line:E._linevalue(line,m))
        high=min(upper,key=lambda line:E._linevalue(line,m))
        if E._linevalue(low,m)>=E._linevalue(high,m):continue
        density=_slice_polynomial(polynomial,low,high,jacobian,budget)
        if any(density):out.append((l,h,density))
        proof.append((l,h,low,high,density))
    return tuple(out),('POLYGON',vertices,'ELIMINATED',i,'JACOBIAN',jacobian,tuple(proof))

def _merge(raw,max_pieces,budget):
    cuts=sorted({v for l,h,_ in raw for v in (l,h)})
    if len(cuts)>max_pieces+1:raise E._Stop(UNKNOWN,'PROJECTED_PIECE_LIMIT')
    out=[]
    for a,b in zip(cuts,cuts[1:]):
        t=(a+b)/2;p=(F(0),)
        budget.spend(len(raw))
        for l,h,q in raw:
            if l<t<h:p=_polyadd(p,q);budget.spend(len(q))
        if not any(p):continue
        # Keep source vertex breakpoints even when adjacent polynomials agree.
        out.append(ProjectionPiece(a,b,E._trim(p)))
    return tuple(out)

def project_exact(variables,laws,constraints,affine,*,max_pieces=E.DEFAULT_PIECES,max_work=E.DEFAULT_WORK):
    vv,ll,cc=_input(variables,laws,constraints,affine,max_pieces,max_work)
    key=evidence_sha((VERSION,vv,ll,cc,affine));budget=E._Budget(max_work)
    def done(status,ps=(),atoms=(),mass=None,details=(),reason=''):
        return ExactProjectionResult(status,ps,atoms,mass,(VERSION,key,details),reason,max_pieces,max_work,budget.work)
    try:
        if len(vv)>2:raise E._Stop(UNSUPPORTED,'DIMENSION_EXCEEDS_EXACT_PROJECTION_CLASS')
        pieces=tuple(E._law_pieces(law) for law in ll)
        proof=tuple(E._prove_law(ps,max_pieces,budget) for ps in pieces)
        co=tuple(dict(affine.terms).get(v,F(0)) for v in vv)
        feasible,rows=E._split_rows(E._rows(vv,cc))
        if not feasible:return done(EXACT,mass=F(0),details=('NULL',proof))
        if not any(co):
            remaining=max_work-budget.work
            if remaining<1:raise E._Stop(UNKNOWN,'RATIONAL_OPERATION_BUDGET_EXHAUSTED')
            result=E.integrate_exact(vv,ll,cc,max_pieces=max_pieces,max_work=remaining)
            budget.spend(result.work)
            if result.status!=EXACT:raise E._Stop(result.status,result.reason)
            return done(EXACT,atoms=((affine.offset,result.mass),) if result.mass else (),mass=result.mass,
                        details=('CONSTANT',proof,result.certificate))
        count=1
        for ps in pieces:count*=len(ps)
        if count>max_pieces:raise E._Stop(UNKNOWN,'PIECE_PRODUCT_BUDGET_EXHAUSTED')
        raw=[];cert=[]
        for box in product(*pieces):
            budget.spend(len(rows)+1)
            ps,detail=(_project_one if len(vv)==1 else _project_two)(box,rows,affine,co,budget)
            raw.extend(ps);cert.append((box,detail))
            if len(raw)>max_pieces:raise E._Stop(UNKNOWN,'PROJECTED_PIECE_LIMIT')
        resultpieces=_merge(raw,max_pieces,budget)
        mass=sum((p.mass() for p in resultpieces),F(0))
        if not 0<=mass<=1:raise E._Stop(UNKNOWN,'INCONSISTENT_PROJECTED_MASS')
        return done(EXACT,resultpieces,mass=mass,details=('DENSITY',proof,tuple(cert)))
    except E._Stop as e:return done(e.status,reason=e.reason)

# ---------- Independent verifier: no polygon clipping or transformed slices ----------
def _all_breakpoints(vv,ll,cc,affine,budget):
    """Independent feasible-vertex enumeration of source polyhedra."""
    good,rows=E._split_rows(E._rows(vv,cc))
    if not good:return ()
    co=tuple(dict(affine.terms).get(v,F(0)) for v in vv)
    times=set()
    for box in product(*(E._law_pieces(l) for l in ll)):
        rr=rows+_boxrows(box)
        if len(vv)==1:
            for z,(a,),_ in rr:
                t=-z/a;budget.spend(len(rr))
                if all(c+b[0]*t<=0 for c,b,_ in rr):times.add(affine.offset+co[0]*t)
        else:
            for (z,(a,b),_),(w,(c,d),_) in combinations(rr,2):
                det=a*d-b*c;budget.spend()
                if not det:continue
                x=(b*w-z*d)/det;y=(z*c-a*w)/det
                budget.spend(len(rr))
                if all(o+xy[0]*x+xy[1]*y<=0 for o,xy,_ in rr):
                    times.add(affine.offset+co[0]*x+co[1]*y)
    return tuple(sorted(times))

def _between(affine,l,h):
    return (Constraint('independent-projection-lower',Affine(l-affine.offset,tuple((v,-c) for v,c in affine.terms)),'<='),
            Constraint('independent-projection-upper',Affine(affine.offset-h,affine.terms),'<='))
def _projection_integral(ps,l,h):
    return sum((E._int(p.coefficients,max(l,p.lo),min(h,p.hi)) for p in ps if max(l,p.lo)<min(h,p.hi)),F(0))

def _independent_query(vv,sourcepieces,cc,budget):
    # Dispatch the original-coordinate independent path-probability mass sweep primitives with
    # a single aggregate checker budget; no transformed producer functions.
    rows=[]
    for c in cc:
        coeffs=tuple(dict(c.affine.terms).get(v,F(0)) for v in vv)
        budget.spend()
        if not any(coeffs):
            if not E._constant_satisfied(c.affine.offset,c.relation):return F(0)
        elif c.relation=='==':return F(0)
        else:rows.append((c.affine.offset,coeffs,c.relation))
    if not vv:return F(1)
    total=F(0)
    for box in product(*sourcepieces):
        budget.spend(1)
        mass=E._sweep_one_dim(box[0],rows,budget) if len(vv)==1 else E._sweep_two_dim(*box,rows,budget)
        if mass<0:raise ValueError('negative independent source mass')
        total+=mass
    if not 0<=total<=1:raise ValueError('invalid independent source mass')
    return total

def verify_exact_projection(variables,laws,constraints,affine,result):
    """Independent check of every polynomial on complete exact partition.

    The density degree is bounded by total source density degree + dimension-1.
    All feasible vertex times of every product-law piece are enumerated by
    pairwise original-coordinate line solves. On each interval, the true CDF
    increment and candidate CDF increment are polynomials of degree at most
    degree+1. Equality at degree+2 distinct points (including 0) proves equality
    identically. A separate total mass check covers omitted tails and atoms.
    """
    try:
        if type(result) is not ExactProjectionResult or result.status!=EXACT:return False
        vv,ll,cc=_input(variables,laws,constraints,affine,result.max_pieces,result.max_work)
        # Bind all producer fields including Jacobian/sign/source-cell provenance.
        if project_exact(vv,ll,cc,affine,max_pieces=result.max_pieces,max_work=result.max_work)!=result:return False
        budget=E._Budget(E.MAX_WORK)
        src=tuple(E._law_pieces(l) for l in ll)
        for ps in src:E._prove_law(ps,result.max_pieces,budget)
        truth=_independent_query(vv,src,cc,budget)
        if result.mass!=truth:return False
        if not affine.terms:
            return result.pieces==() and result.atoms==(((affine.offset,truth),) if truth else ())
        if result.atoms:return False
        if not truth:return result.pieces==()
        # Independent source arrangement (no transformed producer clipping).
        cuts=set(_all_breakpoints(vv,ll,cc,affine,budget))
        if len(cuts)<2:return False
        low,high=min(cuts),max(cuts)
        for p in result.pieces:
            if p.lo<low or p.hi>high:return False
            cuts.update((p.lo,p.hi))
        if any(p.hi>q.lo for p,q in zip(result.pieces,result.pieces[1:])):return False
        # Independent degree ceiling, no reliance on producer degree claim.
        degree=sum(max(len(p)-1 for _,_,p in E._law_pieces(l)) for l in ll)+len(vv)-1
        if any(len(p.coefficients)-1>degree for p in result.pieces):return False
        # Bound checker aggregate work separately; nonaffirmation on exhaustion.
        cuts=sorted(cuts)
        if (len(cuts)-1)*(degree+1)>result.max_pieces:return False
        for l,h in zip(cuts,cuts[1:]):
            n=degree+1
            for j in range(1,n+1):
                t=l+(h-l)*F(j,n)
                cdf=_independent_query(vv,src,cc+_between(affine,l,t),budget)
                if cdf!=_projection_integral(result.pieces,l,t):return False
        return True
    except (ValueError,TypeError,ArithmeticError,AttributeError,AssertionError,E._Stop):return False
