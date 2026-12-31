"""observation projection and risk certified pointwise (almost-everywhere) density bounds after affine pivot.

The finite time cell is NOT integrated or sampled. For each original independent
nonpivot coordinate box, bound its contribution uniformly for almost every time
in the cell. Tail is separately bounded for nonpivot exponential samples.
"""
from dataclasses import dataclass
from fractions import Fraction as F
import heapq
from core.contracts import Affine, Interval, DistributionKind as K, evidence_sha
from verify_r2 import mass_bounds as mb

ZERO=F(0); ONE=F(1); VERSION='r3-affine-pointwise-box/v1'

@dataclass(frozen=True)
class Linear:
    offset:F
    time:F
    coeff:tuple[F,...]
    relation:str='value'

@dataclass(frozen=True)
class DensityNode:
    path:str
    box:tuple[tuple[F,F],...]
    classification:str
    pivot_range:tuple[F,F]
    density_lo:F
    density_hi:F
    mass_lo:F
    mass_hi:F
    split_axis:int|None=None

@dataclass(frozen=True)
class DensityCertificate:
    version:str
    input_sha256:str
    max_splits:int
    exp_cutoff:F
    exp_terms:int
    exp_bits:int
    pivot:int
    jacobian:F
    pivot_map:Linear
    guards:tuple[Linear,...]
    law_proofs:tuple[mb.LawProof,...]
    root_box:tuple[tuple[F,F],...]
    tail_mass:tuple[F,F]
    tail_density_hi:F
    nodes:tuple[DensityNode,...]

@dataclass(frozen=True)
class DensityResult:
    status:str
    lo:F|None
    hi:F|None
    splits:int
    certificate:DensityCertificate|None
    reason:str=''

def _inputs(variables,laws,constraints,affine,time_cell):
    v,l,g=mb._inputs(variables,laws,constraints)
    if type(affine) is not Affine or not affine.variables<=set(v):raise ValueError('invalid affine map')
    if type(time_cell) is Interval: time_cell=(time_cell.lo,time_cell.hi)
    if type(time_cell) is not tuple or len(time_cell)!=2 or any(type(x) is not F for x in time_cell) or not time_cell[0]<time_cell[1]:
        raise ValueError('finite positive-width rational time cell required')
    return v,l,g,affine,time_cell

def _prod_transform(v,l,g,a):
    cof=dict(a.terms);p=max(range(len(v)),key=lambda i:(abs(cof.get(v[i],ZERO)),-i));c=cof[v[p]]
    others=[x for i,x in enumerate(v) if i!=p]
    x=Linear(-a.offset/c,ONE/c,tuple(-cof.get(q,ZERO)/c for q in others))
    gs=[]
    for h in g:
        b=dict(h.affine.terms);k=b.get(v[p],ZERO)
        gs.append(Linear(h.affine.offset+k*x.offset,k*x.time,tuple(b.get(q,ZERO)+k*j for q,j in zip(others,x.coeff)),h.relation))
    gs.append(Linear(l[p].lo-x.offset,-x.time,tuple(-k for k in x.coeff),'<='))
    if l[p].hi is not None:gs.append(Linear(x.offset-l[p].hi,x.time,x.coeff,'<='))
    return p,ONE/abs(c),x,tuple(gs)

def _prod_ext(x,t,box):
    lo=hi=x.offset
    for k,(u,v) in zip((x.time,)+x.coeff,(t,)+box):
        if k>=0:lo+=k*u;hi+=k*v
        else:lo+=k*v;hi+=k*u
    return lo,hi

def _prod_class(gs,t,box):
    partial=False
    for g in gs:
        if g.time==0 and all(k==0 for k in g.coeff):
            v=g.offset
            good=v==0 if g.relation=='==' else v<=0 if g.relation=='<=' else v<0
            if not good:return 'OUT'
            continue
        if g.relation=='==':return 'OUT'
        a,b=_prod_ext(g,t,box)
        if a>=0:return 'OUT'
        if b>0:partial=True
    return 'PARTIAL' if partial else 'IN'

def _prod_pdf(l,a,b,terms,bits):
    # The pivot range has positive width because the time coefficient is nonzero.
    x=max(l.lo,a); y=b if l.hi is None else min(b,l.hi)
    if x>=y:return ZERO,ZERO
    if l.kind is K.UNIFORM:
        z=ONE/(l.hi-l.lo);return z,z
    if l.kind is K.EXPONENTIAL:
        lo=mb._prod_survival(l.rate*y,terms,bits)[0]*l.rate
        hi=mb._prod_survival(l.rate*x,terms,bits)[1]*l.rate
        return lo,hi
    ranges=[]
    for p in l.pieces:
        u,w=max(x,p.support.lo),min(y,p.support.hi)
        if u<w:
            bcoef=mb._prod_bernstein(p.coefficients,u,w)
            ranges.append((max(ZERO,min(bcoef)),max(bcoef)))
    return (min(v[0] for v in ranges),max(v[1] for v in ranges)) if ranges else (ZERO,ZERO)

def _prod_global_pdf(l):
    if l.kind is K.UNIFORM:return ONE/(l.hi-l.lo)
    if l.kind is K.EXPONENTIAL:return l.rate
    return max(max(mb._prod_bernstein(p.coefficients,p.support.lo,p.support.hi)) for p in l.pieces)

def _prod_totals(nodes,j,tail):
    vals={}
    for n in sorted(nodes,key=lambda n:-len(n.path)):
        lo=n.mass_lo*n.density_lo*j;hi=n.mass_hi*n.density_hi*j
        if n.split_axis is not None:
            l,h=vals[n.path+'L'];a,b=vals[n.path+'R']
            lo=max(lo,l+a);hi=min(hi,h+b)
        if not 0<=lo<=hi:raise ValueError('inconsistent pointwise density enclosure')
        vals[n.path]=(lo,hi)
    a,b=vals[''];return a,b+tail

def enclose_density(variables,laws,constraints,affine,time_cell,*,max_splits=128,exp_cutoff=F(16),exp_terms=32,exp_bits=64):
    v,l,g,a,t=_inputs(variables,laws,constraints,affine,time_cell)
    mb._options(max_splits,exp_cutoff,exp_terms,exp_bits)
    if not a.terms:return DensityResult('UNSUPPORTED',None,None,0,None,'constant affine map; use atom mass')
    try:
        proofs=tuple(mb._prod_law_proof(z) for z in l)
        if any(p is None for p in proofs):raise ValueError('law nonnegativity unproved')
        p,j,x,gs=_prod_transform(v,l,g,a)
        others=l[:p]+l[p+1:];root=mb._prod_root(others,exp_cutoff)
        ml,mh=mb._prod_mass(others,root,exp_terms,exp_bits);tail=(ONE-mh,ONE-ml)
        tail_hi=tail[1]*_prod_global_pdf(l[p])*j
        nodes={};heap=[]
        def add(path,box):
            cl=_prod_class(gs,t,box);r=_prod_ext(x,t,box)
            lo,hi=_prod_pdf(l[p],*r,exp_terms,exp_bits) if cl!='OUT' else (ZERO,ZERO)
            if cl=='PARTIAL':lo=ZERO
            ml,mh=mb._prod_mass(others,box,exp_terms,exp_bits)
            n=DensityNode(path,box,cl,r,lo,hi,ml,mh)
            nodes[path]=n
            width=j*(hi*mh-lo*ml)
            if box and width>0:heapq.heappush(heap,(-width,path))
        add('',root);splits=0
        while heap and splits<max_splits:
            _,path=heapq.heappop(heap);n=nodes[path]
            axis=max(range(len(root)),key=lambda i:((n.box[i][1]-n.box[i][0])/(root[i][1]-root[i][0]),-i))
            q,r=n.box[axis];mid=(q+r)/2
            nodes[path]=DensityNode(n.path,n.box,n.classification,n.pivot_range,n.density_lo,n.density_hi,n.mass_lo,n.mass_hi,axis)
            add(path+'L',n.box[:axis]+((q,mid),)+n.box[axis+1:]);add(path+'R',n.box[:axis]+((mid,r),)+n.box[axis+1:]);splits+=1
        flat=tuple(sorted(nodes.values(),key=lambda n:n.path));lo,hi=_prod_totals(flat,j,tail_hi)
        cert=DensityCertificate(VERSION,evidence_sha((v,l,g,a,t)),max_splits,exp_cutoff,exp_terms,exp_bits,p,j,x,gs,proofs,root,tail,tail_hi,flat)
        return DensityResult('EXACT' if lo==hi else 'BOUNDED',lo,hi,splits,cert)
    except (ValueError,OverflowError,ZeroDivisionError) as e:return DensityResult('UNSUPPORTED',None,None,0,None,str(e))

# Independent checker: solve the eliminated sample using an independently
# formed substitution dictionary, rederive every transformed guard and
# calculate every box mass and pointwise bound without producer calls.
def _check_transform(v,l,g,a):
    co=[dict(a.terms).get(q,ZERO) for q in v];m=max(abs(z) for z in co);p=next(i for i,z in enumerate(co) if abs(z)==m)
    q=co[p];indices=[i for i in range(len(v)) if i!=p]
    subt=(-a.offset/q,ONE/q)+tuple(-co[i]/q for i in indices)
    def convert(off,coeff,relation):
        k=coeff[p];res=[off+k*subt[0],k*subt[1]]
        res.extend(coeff[i]+k*subt[j+2] for j,i in enumerate(indices))
        return Linear(res[0],res[1],tuple(res[2:]),relation)
    gs=[]
    for h in g:gs.append(convert(h.affine.offset,[dict(h.affine.terms).get(z,ZERO) for z in v],h.relation))
    gs.append(convert(l[p].lo,[F(-1) if i==p else ZERO for i in range(len(v))],'<='))
    if l[p].hi is not None:gs.append(convert(-l[p].hi,[ONE if i==p else ZERO for i in range(len(v))],'<='))
    return p,abs(ONE/q),Linear(subt[0],subt[1],subt[2:]),tuple(gs)

def _check_ext(x,t,box):
    ends=tuple((k*a,k*b) for k,(a,b) in zip((x.time,)+x.coeff,(t,)+box))
    return x.offset+sum(map(min,ends),ZERO),x.offset+sum(map(max,ends),ZERO)

def _check_class(gs,t,box):
    classes=[]
    for g in gs:
        if not any((g.time,)+g.coeff):
            z=g.offset;valid={'<':z<0,'<=':z<=0,'==':z==0}[g.relation]
            classes.append('IN' if valid else 'OUT');continue
        if g.relation=='==':classes.append('OUT');continue
        lo,hi=_check_ext(g,t,box)
        classes.append('OUT' if lo>=0 else 'IN' if hi<=0 else 'PARTIAL')
    return 'OUT' if 'OUT' in classes else 'PARTIAL' if 'PARTIAL' in classes else 'IN'

def _check_pdf(l,a,b,terms,bits):
    a=max(l.lo,a);b=min(l.hi,b) if l.hi is not None else b
    if b<=a:return ZERO,ZERO
    if l.kind is K.UNIFORM:return (ONE/(l.hi-l.lo),)*2
    if l.kind is K.EXPONENTIAL:
        _,h=mb._check_survival(l.rate*a,terms,bits);lo,_=mb._check_survival(l.rate*b,terms,bits)
        return l.rate*lo,l.rate*h
    coeff=[]
    for p in l.pieces:
        x,y=max(a,p.support.lo),min(b,p.support.hi)
        if y>x:coeff.extend(mb._check_bernstein(p.coefficients,x,y))
    return (max(ZERO,min(coeff)),max(coeff)) if coeff else (ZERO,ZERO)

def _check_global_pdf(l):
    if l.kind is K.UNIFORM:return ONE/(l.hi-l.lo)
    if l.kind is K.EXPONENTIAL:return l.rate
    return max(c for p in l.pieces for c in mb._check_bernstein(p.coefficients,p.support.lo,p.support.hi))

def _linear_shape(x,n):
    return type(x) is Linear and type(x.offset) is F and type(x.time) is F and type(x.coeff) is tuple and len(x.coeff)==n and all(type(z) is F for z in x.coeff) and type(x.relation) is str

def verify_density(variables,laws,constraints,affine,time_cell,result,*,max_splits=None):
    try:
        v,l,g,a,t=_inputs(variables,laws,constraints,affine,time_cell)
        if not a.terms or type(result) is not DensityResult or type(result.status) is not str or result.status not in ('EXACT','BOUNDED') or result.reason:return False
        if any(type(z) is not F for z in (result.lo,result.hi)) or not 0<=result.lo<=result.hi:return False
        if result.status!=('EXACT' if result.lo==result.hi else 'BOUNDED'):return False
        c=result.certificate
        if type(c) is not DensityCertificate or c.version!=VERSION or c.input_sha256!=evidence_sha((v,l,g,a,t)):return False
        mb._options(c.max_splits,c.exp_cutoff,c.exp_terms,c.exp_bits)
        if max_splits is not None and (type(max_splits) is not int or max_splits!=c.max_splits):return False
        if type(result.splits) is not int or not 0<=result.splits<=c.max_splits:return False
        if type(c.law_proofs) is not tuple or len(c.law_proofs)!=len(l) or not all(mb._verify_law(z,p) for z,p in zip(l,c.law_proofs)):return False
        p,j,x,gs=_check_transform(v,l,g,a);others=l[:p]+l[p+1:];n=len(others)
        if type(c.pivot) is not int or c.pivot!=p or type(c.jacobian) is not F or c.jacobian!=j:return False
        if not _linear_shape(c.pivot_map,n) or c.pivot_map!=x or type(c.guards) is not tuple or not all(_linear_shape(y,n) for y in c.guards) or c.guards!=gs:return False
        root=tuple((z.lo,c.exp_cutoff/z.rate if z.kind is K.EXPONENTIAL else z.hi) for z in others)
        if not mb._box_shape(c.root_box,n) or c.root_box!=root:return False
        l0,h0=mb._check_mass(others,root,c.exp_terms,c.exp_bits);tail=(ONE-h0,ONE-l0)
        if type(c.tail_mass) is not tuple or len(c.tail_mass)!=2 or any(type(z) is not F for z in c.tail_mass) or c.tail_mass!=tail:return False
        th=tail[1]*_check_global_pdf(l[p])*j
        if type(c.tail_density_hi) is not F or c.tail_density_hi!=th:return False
        if type(c.nodes) is not tuple or len(c.nodes)!=1+2*result.splits:return False
        nodes={}
        for node in c.nodes:
            if type(node) is not DensityNode or type(node.path) is not str or any(z not in 'LR' for z in node.path) or node.path in nodes:return False
            nodes[node.path]=node
        seen=set();stack=[('',root)];splits=0;values={}
        while stack:
            path,box=stack.pop()
            if path in seen or path not in nodes:return False
            node=nodes[path];seen.add(path)
            if not mb._box_shape(node.box,n) or node.box!=box:return False
            cl=_check_class(gs,t,box);r=_check_ext(x,t,box)
            if type(node.classification) is not str or node.classification!=cl or type(node.pivot_range) is not tuple or len(node.pivot_range)!=2 or any(type(z) is not F for z in node.pivot_range) or node.pivot_range!=r:return False
            lo,hi=_check_pdf(l[p],*r,c.exp_terms,c.exp_bits) if cl!='OUT' else (ZERO,ZERO)
            if cl=='PARTIAL':lo=ZERO
            ml,mh=mb._check_mass(others,box,c.exp_terms,c.exp_bits)
            if any(type(z) is not F for z in (node.density_lo,node.density_hi,node.mass_lo,node.mass_hi)) or (lo,hi,ml,mh)!=(node.density_lo,node.density_hi,node.mass_lo,node.mass_hi):return False
            values[path]=(j*lo*ml,j*hi*mh)
            axis=node.split_axis
            if axis is None:continue
            if type(axis) is not int or not 0<=axis<n or hi*mh<=lo*ml:return False
            widths=[(b-a)/(r-l) for (a,b),(l,r) in zip(box,root)]
            if axis!=widths.index(max(widths)):return False
            a0,b0=box[axis];mid=(a0+b0)/2;left=list(box);right=list(box)
            left[axis]=(a0,mid);right[axis]=(mid,b0)
            stack.extend(((path+'L',tuple(left)),(path+'R',tuple(right))));splits+=1
        if seen!=set(nodes) or splits!=result.splits:return False
        for path in sorted(seen,key=lambda q:-len(q)):
            if nodes[path].split_axis is not None:
                lo,hi=values[path];a1,b1=values[path+'L'];a2,b2=values[path+'R'];values[path]=(max(lo,a1+a2),min(hi,b1+b2))
                if values[path][0]>values[path][1]:return False
        lo,hi=values[''];return (result.lo,result.hi)==(lo,hi+th)
    except Exception:return False
