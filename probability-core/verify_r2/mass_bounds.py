"""path-probability mass rigorous product-law region mass enclosures, with independent verification.

No grid estimates, floating arithmetic, solver risk or prior. variables is
an ordered tuple of original, independent sample IDs. laws is a parallel
tuple or an exact mapping. constraints are fixed canonical mathematical contract affine constraints
(a(x) relation 0). Returned mass omits discrete branch weight;
caller must multiply by already verified path weight exactly once.

Finite boxes use exact marginal polynomial integrals. Strict/closed boundaries
differ only on affine hyperplanes under proven absolutely continuous laws.
Every partial box is retained, not treated as empty. For exponential laws the
clipped root product has explicitly bounded complementary tail.
The proof tree is independently replayed without calling the producer.
"""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from math import comb, factorial
import heapq
from core.contracts import Constraint, DistributionKind, DistributionLaw, evidence_sha

VERSION = "r2-rational-box-mass/v1"
MAX_LAW_CELLS = 256
MAX_POLYNOMIAL_DEGREE = 64
ZERO = F(0)
ONE = F(1)

@dataclass(frozen=True)
class LawProof:
    law_sha256: str
    # Per polynomial piece, positive-width intervals covering it; exact
    # Bernstein coefficients on each interval must all be nonnegative.
    cells: tuple[tuple[tuple[F,F],...],...]

@dataclass(frozen=True)
class BoxNode:
    path: str
    box: tuple[tuple[F,F],...]
    classification: str       # IN, OUT, PARTIAL, a.e. under product law
    mass_lo: F
    mass_hi: F
    split_axis: int|None = None

@dataclass(frozen=True)
class BoundsCertificate:
    version: str
    input_sha256: str
    law_proofs: tuple[LawProof,...]
    max_splits: int
    exp_cutoff: F              # rate * time cutoff, not physical time
    exp_terms: int
    exp_bits: int
    mode: str                  # GLOBAL or BOX
    global_class: str
    root_box: tuple[tuple[F,F],...]
    tail: tuple[F,F]           # Pr(outside finite root) enclosure
    nodes: tuple[BoxNode,...]

@dataclass(frozen=True)
class BoundsResult:
    status: str                # EXACT, BOUNDED, UNSUPPORTED
    lo: F|None
    hi: F|None
    splits: int
    certificate: BoundsCertificate|None
    reason: str = ""

def _inputs(variables,laws,constraints):
    if type(variables) is not tuple or any(type(v) is not str or not v or v!=v.strip() for v in variables) or len(set(variables))!=len(variables):
        raise ValueError("distinct original sample identifiers required")
    if type(laws) is dict:
        if set(laws)!=set(variables): raise ValueError("law/variable set mismatch")
        laws=tuple(laws[v] for v in variables)
    if type(laws) is not tuple or len(laws)!=len(variables) or any(type(l) is not DistributionLaw for l in laws):
        raise ValueError("frozen DistributionLaw for every original sample required")
    if type(constraints) is not tuple or any(type(c) is not Constraint for c in constraints):
        raise ValueError("frozen Constraint tuple required")
    if any(not c.affine.variables<=set(variables) for c in constraints):
        raise ValueError("constraint references absent original sample")
    return variables,laws,constraints

def _options(max_splits,exp_cutoff,exp_terms,exp_bits):
    if type(max_splits) is not int or not 0<=max_splits<=100000:
        raise ValueError("max_splits must be a nonnegative integer <=100000")
    if type(exp_cutoff) is not F or not 0<exp_cutoff<=64:
        raise ValueError("exp_cutoff must be an exact positive Fraction <=64")
    if type(exp_terms) is not int or not 2<=exp_terms<=128:
        raise ValueError("exp_terms outside [2,128]")
    if type(exp_bits) is not int or not 16<=exp_bits<=128:
        raise ValueError("exp_bits outside [16,128]")

def _prod_poly_integral(coeffs,a,b):
    return sum((c*(b**(i+1)-a**(i+1))/F(i+1) for i,c in enumerate(coeffs)),ZERO)

def _prod_bernstein(p,a,b):
    n=len(p)-1
    if n>MAX_POLYNOMIAL_DEGREE: raise ValueError("polynomial degree proof cap exceeded")
    h=b-a
    q=tuple(sum((p[i]*comb(i,j)*a**(i-j)*h**j for i in range(j,n+1)),ZERO)
            for j in range(n+1))
    return tuple(sum((q[j]*F(comb(k,j),comb(n,j)) for j in range(k+1)),ZERO)
                 for k in range(n+1))

def _prod_law_proof(law):
    if law.kind is not DistributionKind.POLYNOMIAL:
        return LawProof(evidence_sha(law),())
    pieces=[];seen=0;total=ZERO
    for p in law.pieces:
        a,b=p.support.lo,p.support.hi
        total+=_prod_poly_integral(p.coefficients,a,b)
        todo=[(a,b)];proved=[]
        while todo:
            seen+=1
            if seen>MAX_LAW_CELLS: return None
            x,y=todo.pop()
            if min(_prod_bernstein(p.coefficients,x,y))>=0:
                proved.append((x,y));continue
            z=(x+y)/2
            if any(sum((c*t**i for i,c in enumerate(p.coefficients)),ZERO)<0 for t in (x,z,y)):
                return None
            # Deterministic subdivision; fail closed if no proof at the cap.
            todo.extend(((z,y),(x,z)))
        pieces.append(tuple(sorted(proved)))
    return LawProof(evidence_sha(law),tuple(pieces)) if total==1 else None

# Shared arithmetic only: directed rounding to dyadic rationals. This avoids
# explosive exact denominators when repeatedly multiplying exponential CDF
# bounds, and is conservative by the floor/ceiling definitions.
def _down(x,bits):
    d=1<<bits
    return F((x.numerator*d)//x.denominator,d)
def _up(x,bits):
    return -_down(-x,bits)

@lru_cache(maxsize=65536)
def _prod_survival(z,terms,bits):
    """Certified exp(-z) via positive series at scaled z and squaring."""
    if z<0:raise ValueError("negative exponential argument")
    m=0;u=z
    while u>1:u/=2;m+=1
    term=ONE;s=ONE
    for n in range(1,terms+1):
        term=term*u/n;s+=term
    next_term=term*u/(terms+1)
    # The tail starts with this next term; subsequent ratios <= u/(terms+2).
    remain=next_term/(ONE-u/(terms+2))
    l,h=_down(ONE/(s+remain),bits),_up(ONE/s,bits)
    for _ in range(m):
        l,h=_down(l*l,bits),_up(h*h,bits)
    return max(ZERO,l),min(ONE,h)

def _prod_marginal(law,a,b,terms,bits):
    if not (law.lo<=a<b and (law.hi is None or b<=law.hi)):
        raise ValueError("box not a nondegenerate support subset")
    if law.kind is DistributionKind.UNIFORM:
        x=(b-a)/(law.hi-law.lo);return x,x
    if law.kind is DistributionKind.EXPONENTIAL:
        l0,h0=_prod_survival(law.rate*a,terms,bits)
        l1,h1=_prod_survival(law.rate*b,terms,bits)
        return max(ZERO,l0-h1),min(ONE,h0-l1)
    mass=ZERO
    for p in law.pieces:
        x=max(a,p.support.lo);y=min(b,p.support.hi)
        if x<y:mass+=_prod_poly_integral(p.coefficients,x,y)
    if not 0<=mass<=1:raise ValueError("unproved or inconsistent density integral")
    return mass,mass

def _prod_mass(laws,box,terms,bits):
    l=h=ONE
    for law,(a,b) in zip(laws,box):
        x,y=_prod_marginal(law,a,b,terms,bits);l*=x;h*=y
    if not 0<=l<=h<=1:raise ValueError("bad box mass interval")
    return l,h

def _prod_class(variables,constraints,box):
    # None upper endpoint means unbounded above; min/max None encode -/+inf.
    positions={v:i for i,v in enumerate(variables)};partial=False
    for c in constraints:
        a=c.affine
        if not a.terms:
            accept=(a.offset==0 if c.relation=="==" else
                    a.offset<=0 if c.relation=="<=" else a.offset<0)
            if not accept:return "OUT"
            continue
        # Any nonconstant affine equality is a null hyperplane.
        if c.relation=="==":return "OUT"
        lo=hi=a.offset
        for v,k in a.terms:
            x,y=box[positions[v]]
            if k>0:
                if lo is not None:lo+=k*x
                if hi is not None:hi=None if y is None else hi+k*y
            else:
                if hi is not None:hi+=k*x
                if lo is not None:lo=None if y is None else lo+k*y
        # For either < or <=, hyperplane boundary at 0 has mass 0.
        if lo is not None and lo>=0:return "OUT"
        if hi is None or hi>0:partial=True
    return "PARTIAL" if partial else "IN"

def _prod_root(laws,cutoff):
    return tuple((law.lo,law.hi if law.hi is not None else cutoff/law.rate) for law in laws)

def _prod_totals(nodes,tail_hi):
    # Postorder. Intersect child sum with parent box upper bound, ensuring
    # nested bounds even with exponential interval errors.
    values={}
    for n in sorted(nodes,key=lambda t:(-len(t.path),t.path)):
        if n.split_axis is not None:
            a,b=values[n.path+"L"];c,d=values[n.path+"R"]
            values[n.path]=(a+c,min(n.mass_hi,b+d))
        elif n.classification=="OUT":values[n.path]=(ZERO,ZERO)
        elif n.classification=="IN":values[n.path]=(n.mass_lo,n.mass_hi)
        else:values[n.path]=(ZERO,n.mass_hi)
        if values[n.path][0]>values[n.path][1]:raise ValueError("inconsistent nested box bounds")
    l,h=values[""]
    return l,min(ONE,h+tail_hi)

def integrate_bounds(variables,laws,constraints,*,max_splits=128,
                     exp_cutoff=F(16),exp_terms=32,exp_bits=64):
    """Finite rational enclosure; max_splits counts actual binary splits.

    EXACT: equal independently justified bounds; BOUNDED: certified unresolved
    mass; UNSUPPORTED: no mathematical claim. Default exponential cutoff 16
    is in rate*delay units; omitted root complement mass is bounded explicitly.
    """
    variables,laws,constraints=_inputs(variables,laws,constraints)
    _options(max_splits,exp_cutoff,exp_terms,exp_bits)
    law_proofs=[]
    try:
        for law in laws:
            proof=_prod_law_proof(law)
            if proof is None:
                return BoundsResult("UNSUPPORTED",None,None,0,None,"density nonnegativity not proved")
            law_proofs.append(proof)
    except ValueError as exc:
        return BoundsResult("UNSUPPORTED",None,None,0,None,str(exc))
    identity=evidence_sha((variables,laws,constraints))
    full=tuple((law.lo,law.hi) for law in laws)
    gc=_prod_class(variables,constraints,full)
    if gc!="PARTIAL":
        x=ONE if gc=="IN" else ZERO
        cert=BoundsCertificate(VERSION,identity,tuple(law_proofs),max_splits,exp_cutoff,exp_terms,exp_bits,
                               "GLOBAL",gc,(),(ZERO,ZERO),())
        return BoundsResult("EXACT",x,x,0,cert)
    root=_prod_root(laws,exp_cutoff)
    try:
        rlo,rhi=_prod_mass(laws,root,exp_terms,exp_bits)
        tail=(ONE-rhi,ONE-rlo)
        nodes={};heap=[]
        def add(path,box):
            cl=_prod_class(variables,constraints,box);l,h=_prod_mass(laws,box,exp_terms,exp_bits)
            nodes[path]=BoxNode(path,box,cl,l,h)
            if cl=="PARTIAL" and h>0:heapq.heappush(heap,(-h,path))
        add("",root);splits=0
        while heap and splits<max_splits:
            _,path=heapq.heappop(heap);n=nodes[path]
            # Split dimension by relative width; index breaks ties.
            axis=max(range(len(variables)),key=lambda i:((n.box[i][1]-n.box[i][0])/(root[i][1]-root[i][0]),-i))
            x,y=n.box[axis];z=(x+y)/2
            left=n.box[:axis]+((x,z),)+n.box[axis+1:]
            right=n.box[:axis]+((z,y),)+n.box[axis+1:]
            nodes[path]=BoxNode(n.path,n.box,n.classification,n.mass_lo,n.mass_hi,axis)
            add(path+"L",left);add(path+"R",right);splits+=1
        flat=tuple(sorted(nodes.values(),key=lambda x:x.path))
        lo,hi=_prod_totals(flat,tail[1])
        cert=BoundsCertificate(VERSION,identity,tuple(law_proofs),max_splits,exp_cutoff,exp_terms,exp_bits,
                               "BOX",gc,root,tail,flat)
        return BoundsResult("EXACT" if lo==hi else "BOUNDED",lo,hi,splits,cert)
    except (ValueError,OverflowError,ZeroDivisionError) as exc:
        return BoundsResult("UNSUPPORTED",None,None,0,None,str(exc))

# -------- independent evidence replay --------
# Do not call _prod_* or integrate_bounds. Shared dataclasses, exact rational
# floor/ceil and input shape checks are not semantic search.

def _check_antiderivative(coefficients,x):
    # Horner evaluation of antiderivative whose constant is zero.
    out=ZERO
    for k,a in reversed(tuple(enumerate(coefficients,1))):
        out=(out+a/F(k))*x
    return out

def _check_poly_integral(p,a,b):
    return _check_antiderivative(p,b)-_check_antiderivative(p,a)

def _check_bernstein(p,a,b):
    n=len(p)-1
    if n>MAX_POLYNOMIAL_DEGREE:raise ValueError("polynomial degree")
    # Independent exact formula: x=a(1-u)+bu and raise each monomial to
    # degree n by multiplying by ((1-u)+u)^(n-i).
    out=[]
    for k in range(n+1):
        v=ZERO
        for i,c in enumerate(p):
            lower=max(0,k-(n-i));upper=min(i,k)
            for j in range(lower,upper+1):
                v+=c*comb(i,j)*a**(i-j)*b**j*comb(n-i,k-j)
        out.append(v/F(comb(n,k)))
    return tuple(out)

def _verify_law(law,proof):
    if type(proof) is not LawProof or proof.law_sha256!=evidence_sha(law) or type(proof.cells) is not tuple:
        return False
    if law.kind is DistributionKind.UNIFORM:
        return proof.cells==() and law.hi is not None and law.hi>law.lo
    if law.kind is DistributionKind.EXPONENTIAL:
        return proof.cells==() and law.lo==0 and law.hi is None and law.rate>0
    if len(proof.cells)!=len(law.pieces) or sum(map(len,proof.cells))>MAX_LAW_CELLS:return False
    total=ZERO
    for p,cells in zip(law.pieces,proof.cells):
        if type(cells) is not tuple or not cells:return False
        cursor=p.support.lo
        for cell in cells:
            if type(cell) is not tuple or len(cell)!=2 or any(type(x) is not F for x in cell):return False
            a,b=cell
            if cursor!=a or not a<b<=p.support.hi:return False
            if min(_check_bernstein(p.coefficients,a,b))<0:return False
            cursor=b
        if cursor!=p.support.hi:return False
        total+=_check_poly_integral(p.coefficients,p.support.lo,p.support.hi)
    return total==1

@lru_cache(maxsize=65536)
def _check_survival(z,terms,bits):
    if z<0:raise ValueError("negative exponential argument")
    m=0
    while z>2**m:m+=1
    u=z/F(2**m)
    s=sum((u**n/F(factorial(n)) for n in range(terms+1)),ZERO)
    remain=(u**(terms+1)/factorial(terms+1))*F(terms+2)/(F(terms+2)-u)
    l=_down(ONE/(s+remain),bits);h=_up(ONE/s,bits)
    for _ in range(m):
        l=_down(l**2,bits);h=_up(h**2,bits)
    return max(l,ZERO),min(h,ONE)

def _check_mass(laws,box,terms,bits):
    vals=[]
    for law,interval in zip(laws,box):
        if type(interval) is not tuple or len(interval)!=2 or any(type(v) is not F for v in interval):
            raise ValueError("box interval shape")
        x,y=interval
        if not law.lo<=x<y or law.hi is not None and y>law.hi:raise ValueError("box support")
        if law.kind is DistributionKind.UNIFORM:
            m=(y-x)/(law.hi-law.lo);vals.append((m,m))
        elif law.kind is DistributionKind.EXPONENTIAL:
            ax,bx=_check_survival(law.rate*x,terms,bits);ay,by=_check_survival(law.rate*y,terms,bits)
            vals.append((max(ZERO,ax-by),min(ONE,bx-ay)))
        else:
            z=ZERO
            for p in law.pieces:
                a,b=max(x,p.support.lo),min(y,p.support.hi)
                if b>a:z+=_check_poly_integral(p.coefficients,a,b)
            vals.append((z,z))
    out=[ONE,ONE]
    for l,h in vals:
        if not 0<=l<=h<=1:raise ValueError("marginal mass proof")
        out[0]*=l;out[1]*=h
    return tuple(out)

def _check_class(variables,constraints,box):
    bounds=dict(zip(variables,box));classes=[]
    for c in constraints:
        if len(c.affine.terms)==0:
            z=c.affine.offset
            truth={"<":z<0,"<=":z<=0,"==":z==0}[c.relation]
            classes.append("IN" if truth else "OUT");continue
        if c.relation=="==":
            classes.append("OUT");continue
        low=[];high=[]
        for v,k in c.affine.terms:
            a,b=bounds[v]
            if b is None:
                low.append(k*a if k>0 else None)
                high.append(None if k>0 else k*a)
            else:
                low.append(min(k*a,k*b));high.append(max(k*a,k*b))
        bottom=None if None in low else c.affine.offset+sum(low,ZERO)
        top=None if None in high else c.affine.offset+sum(high,ZERO)
        if bottom is not None and bottom>=0:classes.append("OUT")
        elif top is not None and top<=0:classes.append("IN")
        else:classes.append("PARTIAL")
    if "OUT" in classes:return "OUT"
    if "PARTIAL" in classes:return "PARTIAL"
    return "IN"

def _box_shape(box, dimension):
    return (type(box) is tuple and len(box)==dimension and
            all(type(i) is tuple and len(i)==2 and
                all(type(x) is F for x in i) and i[0]<i[1] for i in box))

def verify_bounds(variables,laws,constraints,result,*,max_splits=None):
    """Check geometry, law nonnegativity, mass and budget independently.

    Reject unknown/unsupported/mutated proof instead of converting it to a
    successful certificate. Supplying max_splits binds the caller's cap.
    """
    try:
        variables,laws,constraints=_inputs(variables,laws,constraints)
        if type(result) is not BoundsResult or type(result.status) is not str or result.status not in ("EXACT","BOUNDED") or result.reason:
            return False
        if any(type(v) is not F for v in (result.lo,result.hi)) or not 0<=result.lo<=result.hi<=1:
            return False
        if result.status!=("EXACT" if result.lo==result.hi else "BOUNDED"):return False
        c=result.certificate
        if type(c) is not BoundsCertificate or c.version!=VERSION or c.input_sha256!=evidence_sha((variables,laws,constraints)):
            return False
        _options(c.max_splits,c.exp_cutoff,c.exp_terms,c.exp_bits)
        if max_splits is not None and (type(max_splits) is not int or c.max_splits!=max_splits):return False
        if type(result.splits) is not int or not 0<=result.splits<=c.max_splits:return False
        if type(c.law_proofs) is not tuple or len(c.law_proofs)!=len(laws) or not all(_verify_law(a,b) for a,b in zip(laws,c.law_proofs)):
            return False
        gc=_check_class(variables,constraints,tuple((l.lo,l.hi) for l in laws))
        if c.global_class!=gc:return False
        if type(c.tail) is not tuple or len(c.tail)!=2 or any(type(x) is not F for x in c.tail):
            return False
        if gc!="PARTIAL":
            x=ONE if gc=="IN" else ZERO
            return (c.mode=="GLOBAL" and c.root_box==() and c.tail==(ZERO,ZERO)
                    and c.nodes==() and result.splits==0 and result.lo==result.hi==x)
        if c.mode!="BOX" or not _box_shape(c.root_box,len(variables)) or type(c.nodes) is not tuple:
            return False
        root=tuple((l.lo,c.exp_cutoff/l.rate if l.kind is DistributionKind.EXPONENTIAL else l.hi) for l in laws)
        if root!=c.root_box:return False
        rootlo,roothi=_check_mass(laws,root,c.exp_terms,c.exp_bits)
        tail=(ONE-roothi,ONE-rootlo)
        if type(c.tail) is not tuple or len(c.tail)!=2 or any(type(x) is not F for x in c.tail) or c.tail!=tail:
            return False
        if len(c.nodes)!=1+2*result.splits:return False
        records={}
        for n in c.nodes:
            if type(n) is not BoxNode or type(n.path) is not str or any(k not in "LR" for k in n.path) or n.path in records:
                return False
            records[n.path]=n
        if "" not in records:return False
        stack=[("",root)];visited=set();split_count=0
        leaves={}
        while stack:
            path,box=stack.pop()
            if path in visited or path not in records:return False
            n=records[path];visited.add(path)
            if not _box_shape(n.box,len(variables)) or n.box!=box:return False
            if n.classification!=_check_class(variables,constraints,box):return False
            m=_check_mass(laws,box,c.exp_terms,c.exp_bits)
            if any(type(v) is not F for v in (n.mass_lo,n.mass_hi)) or m!=(n.mass_lo,n.mass_hi):return False
            axis=n.split_axis
            if axis is None:
                leaves[path]=(ZERO,ZERO) if n.classification=="OUT" else m if n.classification=="IN" else (ZERO,m[1])
                continue
            if type(axis) is not int or not 0<=axis<len(variables) or n.classification!="PARTIAL" or m[1]<=0:
                return False
            # Verify deterministic axis from expected box. Geometric soundness
            # does not depend on the priority order of eligible nodes.
            widths=[
                (b-a)/(y-x) for (a,b),(x,y) in zip(box,root)]
            if axis!=widths.index(max(widths)):return False
            split_count+=1
            a,b=box[axis];mid=(a+b)/2
            expectedL=list(box);expectedR=list(box)
            expectedL[axis]=(a,mid);expectedR[axis]=(mid,b)
            stack.append((path+"L",tuple(expectedL)));stack.append((path+"R",tuple(expectedR)))
        if visited!=set(records) or split_count!=result.splits:return False
        # Disjoint interiors cover parent up to null faces; parent cap
        # conservatively intersects child interval sum.
        for path in sorted(visited,key=lambda s:-len(s)):
            if path in leaves:continue
            a,b=leaves[path+"L"];d,e=leaves[path+"R"]
            leaves[path]=(a+d,min(records[path].mass_hi,b+e))
            if leaves[path][0]>leaves[path][1]:return False
        lo,hi=leaves[""];hi=min(ONE,hi+tail[1])
        return (lo,hi)==(result.lo,result.hi)
    except Exception:
        return False
