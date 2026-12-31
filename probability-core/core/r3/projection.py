"""observation projection and risk source-bound observation projection. No formal diagnosis.

The canonical MASS cover and path-probability mass mass ledger are mandatory verified inputs.
Exact densities are algebraic pushforwards, not histogram approximations.
The fallback encloses pointwise densities and retains omitted event mass once.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from core.contracts import (Class, Affine, Interval, ObservationUnit, UnitKind,
   ObsDimension,TimePrecision,Termination,evidence_sha)
from core.r2.measure import _laws
from verify_r3.exact_projection import project_exact
from verify_r3.rank_projection import project_rank
from verify_r3.density_bounds import enclose_density
from .source_postword import project_postword

@dataclass(frozen=True)
class PathProjection:
    region_id:str; region_sha:str; class_id:Class
    word:tuple|None; kind:str; affine:Affine|None
    weight:F; r2_mass:Interval; method:str; certificate:object|None

@dataclass(frozen=True)
class BoxRow:
    region_id:str; lo:F; hi:F; split_budget:int; proof:object

@dataclass(frozen=True)
class ProjectionResult:
    input_sha:str; raw_sha:str; joint_key:str; original_joint_key:str
    tree_sha:str; measure_sha:str; source_scope:str; source_map:object|None
    paths:tuple; boxes:tuple
    cells:tuple; atoms:tuple; unresolved:Interval
    r3_splits:int; time_splits:int; box_splits:int; requested_splits:int
    effective_splits:int; formal_solver_calls:int=0
    @property
    def sha(self):return evidence_sha(self)

def ck(b,msg):
    if not b:raise ValueError(msg)
def region_masses(r2):
    a={}
    for x in r2.contributions:
        p,q=a.get(x.region_id,(F(0),F(0)))
        a[x.region_id]=(p+x.lower,q+x.upper)
    return {k:Interval(p,min(F(1),q)) for k,(p,q) in a.items()}
def add_intervals(xs):
    xs=tuple(xs)
    return Interval(sum((x.lo for x in xs),F(0)),sum((x.hi for x in xs),F(0)))
def clip_mass(x):
    return Interval(x.lo,min(F(1),x.hi))
def poly_add(p,q):
    a=[F(0)]*max(len(p),len(q))
    for i,v in enumerate(p):a[i]+=v
    for i,v in enumerate(q):a[i]+=v
    while len(a)>1 and a[-1]==0:a.pop()
    return tuple(a)
def poly_integral(p,a,b):
    return sum((v*(b**(i+1)-a**(i+1))/F(i+1) for i,v in enumerate(p)),F(0))
def polynomial_at_cell(pieces,a,b):
    out=(F(0),)
    for p in pieces:
        if p.lo<=a<b<=p.hi:out=poly_add(out,p.coefficients)
        elif max(a,p.lo)<min(b,p.hi):raise ValueError('cell cuts a polynomial piece')
    return out

def _desc(tree,n,source_rows):
    r=n.region;o=tree.contract.observation
    if source_rows is not None:
        row=source_rows[r.id]
        return (row.kind,row.word,row.first_completion)
    if n.phase=='TIE_ZERO':return ('TIE_ZERO',None,None)
    if n.phase=='FRONTIER':return ('UNRESOLVED',None,None)
    if tree.policy.termination_observable or o.map_id not in ('completion_time_continuous','external_word_first_completion_time','r1-word-only','r1-time-only','r1-word-time'):
        return ('UNRESOLVED',None,None)
    if r.first_completion is not None and not n.record_complete:return ('UNRESOLVED',None,None)
    word=tuple(s.observed_label for s in r.history if s.observed_label is not None) if ObsDimension.WORD in o.dimensions else None
    if ObsDimension.TIME not in o.dimensions:return ('WORD',word,None)
    if not tree.policy.completion_time_available or r.first_completion is None:return ('MISSING_TIME',word,None)
    return ('AFFINE_TIME_WORD',word,r.first_completion)

def _piece_cert(tree,n,kind,a,m):
    if kind=='TIE_ZERO':return 'ZERO',None
    if kind=='UNRESOLVED':return 'UNRESOLVED',None
    if kind in ('WORD','MISSING_TIME') or not a.terms:return 'R2_MASS',None
    r=n.region;vs=tuple(s.id for s in r.samples);ls=_laws(tree,r)
    x=project_exact(vs,ls,r.mass_constraints,a)
    if x.status=='EXACT':return 'EXACT',x
    z=project_rank(vs,ls,r.mass_constraints,a)
    if z.status=='EXACT':return 'RANK',z
    return 'BOX',None

def _grid(tree,paths,max_splits):
    H=tree.contract.task.horizon
    words={p.word for p in paths if p.method in ('EXACT','RANK','BOX')}
    cuts={w:{F(0),H} for w in words}
    bounded={p.word for p in paths if p.method=='BOX'}
    for p in paths:
        if p.method in ('EXACT','RANK'):
            for z in p.certificate.pieces:
                ck(F(0)<=z.lo<z.hi<=H,'density outside recorded horizon')
                cuts[p.word].update((z.lo,z.hi))
    # Fixed finite geometric grid is explicitly charged for each new cut.
    # No density inference is made from this grid or from a mass/width quotient.
    used=0
    for w in sorted(bounded,key=repr):
        for i in range(1,32):
            if used>=max_splits:break
            a=H*F(i,32)
            if a not in cuts[w]:cuts[w].add(a);used+=1
    return {w:tuple(sorted(v)) for w,v in cuts.items()},used

def _raw_mass_from_exact(p,lo,hi):
    return p.weight*sum((poly_integral(z.coefficients,max(lo,z.lo),min(hi,z.hi))
             for z in p.certificate.pieces if max(lo,z.lo)<min(hi,z.hi)),F(0))

def _assemble(tree,r2,paths,boxes,grid):
    from verify_r3.risk import DensityCell,BoundDensityCell,MassCell
    from verify_core.math_primitives import polynomial_range
    c=tree.contract
    # Reuse the tighter independently conserved shared frontier bound,
    # not the sum of every loose per-history upper bound.
    unresolved=clip_mass(add_intervals((r2.ledger.frontier_mass,)+tuple(
        p.r2_mass for p in paths if p.method=='UNRESOLVED' and tree.byid[p.region_id].phase!='FRONTIER')))
    rows={p.region_id:p for p in paths}
    if c.observation.precision is TimePrecision.QUANTIZED:
        # Each path-probability mass bin query has already been checked as a true observation unit.
        # Exact affine projection may tighten its mass, without changing the map.
        if not r2.finite_projection:
            return (),(),Interval(F(0),F(1))
        agg={}
        for x in r2.contributions:
            if x.unit is None:continue
            p=rows[x.region_id];unit=x.unit;v=Interval(x.lower,x.upper)
            if p.method in ('EXACT','RANK') and unit.kind is UnitKind.BIN:
                m=_raw_mass_from_exact(p,unit.lo,unit.hi)
                ck(v.lo<=m<=v.hi,'exact density bin contradicts R2 mass proof');v=Interval(m,m)
            k=(unit,x.class_id);agg.setdefault(k,[]).append((v,evidence_sha((x,p))))
        cells=[]
        for u in sorted({k[0] for k in agg},key=repr):
            a=agg.get((u,Class.H0),[]);b=agg.get((u,Class.H1),[])
            refs=tuple(sorted(set(h for _,h in a+b)))
            cells.append(MassCell(u,clip_mass(add_intervals(v for v,_ in a)),clip_mass(add_intervals(v for v,_ in b)),refs))
        return tuple(cells),(),unresolved
    atoms={}
    for p in paths:
        if p.method!='R2_MASS':continue
        unit=ObservationUnit(UnitKind.WORD,word=p.word) if p.kind=='WORD' else (ObservationUnit(UnitKind.MISSING,word=p.word) if p.kind=='MISSING_TIME' else ObservationUnit(UnitKind.ATOM,word=p.word,value=p.affine.offset))
        atoms.setdefault((unit,p.class_id),[]).append(p)
    atomic=[]
    for u in sorted({k[0] for k in atoms},key=repr):
        a=atoms.get((u,Class.H0),[]);b=atoms.get((u,Class.H1),[])
        atomic.append(MassCell(u,clip_mass(add_intervals(p.r2_mass for p in a)),clip_mass(add_intervals(p.r2_mass for p in b)),tuple(sorted(evidence_sha(p) for p in a+b))))
    cells=[];bbox={(b.region_id,b.lo,b.hi):b for b in boxes}
    for w,points in sorted(grid.items(),key=lambda k:repr(k[0])):
        relevant=[p for p in paths if p.word==w and p.method in ('EXACT','RANK','BOX')]
        for a,b in zip(points,points[1:]):
            polys={i:(F(0),) for i in (Class.H0,Class.H1)}
            ranges={i:[] for i in polys};refs=[];bounded=False
            for p in relevant:
                if p.method=='BOX':
                    z=bbox[p.region_id,a,b];ranges[p.class_id].append(Interval(p.weight*z.proof.lo,p.weight*z.proof.hi));refs.append(evidence_sha(z));bounded=True
                else:
                    f=polynomial_at_cell(p.certificate.pieces,a,b)
                    polys[p.class_id]=poly_add(polys[p.class_id],tuple(p.weight*v for v in f));refs.append(evidence_sha(p))
            u=ObservationUnit(UnitKind.DENSITY_INTERVAL,word=w,lo=a,hi=b)
            refs=tuple(sorted(set(refs)))
            if not bounded:
                cells.append(DensityCell(u,polys[Class.H0],polys[Class.H1],refs))
            else:
                for i in polys:
                    p=polynomial_range(polys[i],a,b)
                    ranges[i].append(Interval(max(F(0),p.lower),p.upper))
                cells.append(BoundDensityCell(u,add_intervals(ranges[Class.H0]),add_intervals(ranges[Class.H1]),refs))
    return tuple(cells),tuple(atomic),unresolved

def project(tree,r2,raw,*,source_postword=False,requested_splits=256):
    ck(type(requested_splits) is int and requested_splits>=0,'projection budget')
    c=tree.contract
    from verify_r2.measure_checker import verify_measure
    from pathlib import Path
    root=Path(__file__).resolve().parents[2]
    sources=(root/'r1_evidence/policy_sources/pilot_candidate_7571304.tar.gz',root/'r1_evidence/policy_sources/execution_ledger.csv') if r2.source_scope=='SOURCE_POLICY_REPLAYED_PILOT000' else None
    vr=verify_measure(tree,raw,r2,policy_sources=sources,expected_requested_splits=r2.requested_splits)
    ck(vr.status=='PASS','R2 proof invalid')
    source=project_postword(tree,raw) if source_postword else None
    sr=None if source is None else {x.region_id:x for x in source.rows}
    masses=region_masses(r2);paths=[]
    remaining=min(requested_splits,c.budget.max_splits-tree.used_splits-r2.used_splits)
    ck(remaining>=0,'R3 residual budget')
    for n in tree.leaves:
        r=n.region;kind,word,a=_desc(tree,n,sr);m=masses[r.id]
        method,proof=_piece_cert(tree,n,kind,a,m)
        if method in ('EXACT','RANK'):
            mass=proof.mass*r.weight;ck(m.lo<=mass<=m.hi,'projection contradicts verified history mass')
        paths.append(PathProjection(r.id,evidence_sha(r),r.event_class,word,kind,a,r.weight,m,method,proof))
    # No continuous fallback needed for actual quantized data; use path-probability mass bin mass.
    if c.observation.precision is TimePrecision.QUANTIZED:
        grid={};time_splits=0
    else:grid,time_splits=_grid(tree,paths,remaining//2)
    boxes=[];used=0
    targets=[(p,a,b) for p in paths if p.method=='BOX' for a,b in zip(grid.get(p.word,())[:-1],grid.get(p.word,())[1:])]
    for idx,(p,a,b) in enumerate(targets):
        n=tree.byid[p.region_id];r=n.region;vs=tuple(s.id for s in r.samples);ls=_laws(tree,r)
        # Equitable allocation of actual residual; no hidden per-leaf allowance.
        limit=(remaining-time_splits-used)//(len(targets)-idx)
        f=enclose_density(vs,ls,r.mass_constraints,p.affine,(a,b),max_splits=limit)
        ck(f.status in ('EXACT','BOUNDED') and f.lo is not None and f.hi is not None,'pointwise proof unavailable; cannot project')
        used+=f.splits;boxes.append(BoxRow(p.region_id,a,b,limit,f))
    # A second conservation check: the pointwise enclosure integrated
    # over the whole bounded observation support must intersect the
    # independently certified original event-region probability.
    if c.observation.precision is not TimePrecision.QUANTIZED:
        for p in paths:
            if p.method=='BOX':
                rr=[z for z in boxes if z.region_id==p.region_id]
                L=sum((p.weight*(z.hi-z.lo)*z.proof.lo for z in rr),F(0))
                U=sum((p.weight*(z.hi-z.lo)*z.proof.hi for z in rr),F(0))
                ck(max(L,p.r2_mass.lo)<=min(U,p.r2_mass.hi),'pointwise enclosure conflicts with original path mass')
    cells,atoms,unknown=_assemble(tree,r2,paths,boxes,grid)
    scope='SOURCE_POLICY_BOUND_CONTINUOUS_POSTWORD' if source else r2.source_scope
    return ProjectionResult(c.semantic_sha,c.source_raw_sha,source.source_joint_key if source else c.joint_key,c.joint_key,evidence_sha(tree),evidence_sha(r2),scope,source,tuple(paths),tuple(boxes),cells,atoms,unknown,time_splits+used,time_splits,used,requested_splits,remaining)
