"""Independently reconstruct every observation row, proof, and aggregate.
Does not invoke the projection producer or either density producer."""
from fractions import Fraction as F
from pathlib import Path
from core.contracts import (Class,Interval,ObservationUnit,UnitKind,ObsDimension,
    TimePrecision,evidence_sha)
from core.r3.projection import ProjectionResult,PathProjection,BoxRow
from verify_r2.measure_checker import verify_measure
from verify_r3.exact_projection import verify_exact_projection
from verify_r3.rank_projection import verify_rank
from verify_r3.density_bounds import verify_density
from verify_r3.source_postword_checker import verify_source_projection
from verify_core.math_primitives import polynomial_range

def require(b,m):
    if not b:raise ValueError(m)
def sum_interval(seq,cap=None):
    seq=list(seq);a=sum((x.lo for x in seq),F(0));b=sum((x.hi for x in seq),F(0))
    return Interval(a,min(b,cap) if cap is not None else b)
def ref_tuple(xs):return tuple(sorted(set(xs)))
def integ(p,a,b):
    return sum((coef*(b**(k+1)-a**(k+1))/(k+1) for k,coef in enumerate(p)),F(0))

def verify_projection(tree,r2,raw,res,*,expected_splits,source_postword=False):
    try:
        c=tree.contract
        require(type(res) is ProjectionResult and res.formal_solver_calls==0,'type/status')
        root=Path(__file__).resolve().parents[1];policy=(root/'r1_evidence/policy_sources/pilot_candidate_7571304.tar.gz',root/'r1_evidence/policy_sources/execution_ledger.csv') if r2.source_scope=='SOURCE_POLICY_REPLAYED_PILOT000' else None
        require(verify_measure(tree,raw,r2,policy_sources=policy,expected_requested_splits=r2.requested_splits).status=='PASS','invalid source measure')
        require((res.input_sha,res.raw_sha,res.original_joint_key,res.tree_sha,res.measure_sha)==(c.semantic_sha,c.source_raw_sha,c.joint_key,evidence_sha(tree),evidence_sha(r2)),'identity')
        if source_postword:
            require(res.source_map is not None and verify_source_projection(tree,raw,res.source_map),'source word map')
            require(res.joint_key==res.source_map.source_joint_key and res.source_scope=='SOURCE_POLICY_BOUND_CONTINUOUS_POSTWORD','source key')
            sm={x.region_id:x for x in res.source_map.rows}
        else:
            require(res.source_map is None and res.joint_key==c.joint_key and res.source_scope==r2.source_scope,'conditional key');sm=None
        cap=min(expected_splits,c.budget.max_splits-tree.used_splits-r2.used_splits)
        require(type(expected_splits) is int and expected_splits>=0 and res.requested_splits==expected_splits and res.effective_splits==cap and cap>=0,'budget')
        byreg={}
        for x in r2.contributions:byreg.setdefault(x.region_id,[]).append(Interval(x.lower,x.upper))
        tmap={t.id:t for t in c.model.transitions};area={};path_map={};law_map={}
        require(len(res.paths)==len(tree.leaves),'leaf cover')
        for node,p in zip(tree.leaves,res.paths):
            r=node.region;vs=tuple(s.id for s in r.samples);ls=tuple(tmap[s.transition_id].law for s in r.samples)
            require(all(evidence_sha(l)==s.law_sha256 for l,s in zip(ls,r.samples)),'law binding')
            law_map[r.id]=(vs,ls,r.mass_constraints)
            m=sum_interval(byreg[r.id],F(1))
            require(type(p) is PathProjection and (p.region_id,p.region_sha,p.class_id,p.weight,p.r2_mass)==(r.id,evidence_sha(r),r.event_class,r.weight,m),'path binding')
            word=None;fc=None
            if sm is not None:kind,word,fc=sm[r.id].kind,sm[r.id].word,sm[r.id].first_completion
            elif node.phase=='TIE_ZERO':kind='TIE_ZERO'
            elif node.phase=='FRONTIER' or tree.policy.termination_observable or c.observation.map_id not in ('completion_time_continuous','external_word_first_completion_time','r1-word-only','r1-time-only','r1-word-time') or (r.first_completion is not None and not node.record_complete):kind='UNRESOLVED'
            else:
                if ObsDimension.WORD in c.observation.dimensions:
                    word=tuple(tmap[s.transition_id].label for s in r.history if tmap[s.transition_id].label is not None)
                if ObsDimension.TIME not in c.observation.dimensions:kind='WORD'
                elif r.first_completion is None or not tree.policy.completion_time_available:kind='MISSING_TIME'
                else:kind='AFFINE_TIME_WORD';fc=r.first_completion
            require((p.kind,p.word,p.affine)==(kind,word,fc),'actual observation map')
            if kind in ('TIE_ZERO','UNRESOLVED','WORD','MISSING_TIME') or not fc.terms:
                expected={'TIE_ZERO':'ZERO','UNRESOLVED':'UNRESOLVED','WORD':'R2_MASS','MISSING_TIME':'R2_MASS','AFFINE_TIME_WORD':'R2_MASS'}[kind]
                require(p.method==expected and p.certificate is None,'non-density type')
                if kind=='TIE_ZERO':require(m.lo==m.hi==0,'tie mass')
            elif p.method in ('EXACT','RANK'):
                checker=verify_exact_projection if p.method=='EXACT' else verify_rank
                require(checker(vs,ls,r.mass_constraints,fc,p.certificate),'independent density identity')
                cert=p.certificate
                require(not cert.atoms and m.lo<=cert.mass*r.weight<=m.hi,'density integral/source mass')
                require(all(F(0)<=z.lo<z.hi<=c.task.horizon for z in cert.pieces),'projection outside bounded observation')
                require(all(x.hi<=y.lo for x,y in zip(cert.pieces,cert.pieces[1:])),'overlap')
                require(sum((integ(z.coefficients,z.lo,z.hi) for z in cert.pieces),F(0))==cert.mass,'density integral')
            else:
                require(p.method=='BOX' and p.certificate is None,'unrecognized projection method')
            path_map[r.id]=p
        # Reconstruct continuous domain and every budgeted time/space cell.
        grids={};time_used=0;H=c.task.horizon
        if c.observation.precision is not TimePrecision.QUANTIZED:
            for p in res.paths:
                if p.method in ('EXACT','RANK','BOX'):
                    pts=grids.setdefault(p.word,{F(0),H})
                    if p.certificate:
                        for z in p.certificate.pieces:pts|={z.lo,z.hi}
            for w in sorted({p.word for p in res.paths if p.method=='BOX'},key=repr):
                for k in range(1,32):
                    pt=F(k,32)*H
                    if time_used>=cap//2:break
                    if pt not in grids[w]:grids[w].add(pt);time_used+=1
        grids={w:sorted(pts) for w,pts in grids.items()}
        expected_boxes=[]
        for p in res.paths:
            if p.method=='BOX':
                v=grids.get(p.word,[]);expected_boxes.extend((p,a,b) for a,b in zip(v,v[1:]))
        require(len(expected_boxes)==len(res.boxes),'pointwise proof coverage')
        used=0;boxmap={}
        for j,((p,a,b),z) in enumerate(zip(expected_boxes,res.boxes)):
            limit=(cap-time_used-used)//(len(expected_boxes)-j)
            require(type(z) is BoxRow and (z.region_id,z.lo,z.hi,z.split_budget)==(p.region_id,a,b,limit),'box identity or budget')
            vs,ls,guards=law_map[p.region_id]
            require(verify_density(vs,ls,guards,p.affine,(a,b),z.proof,max_splits=limit),'independent pointwise proof rejected')
            used+=z.proof.splits;boxmap[p.region_id,a,b]=z
        require((res.time_splits,res.box_splits,res.r3_splits)==(time_used,used,time_used+used) and time_used+used<=cap,'global projection splits')
        # Each original event mass must intersect the full integral of
        # its independently checked time-cell envelope. This is an extra
        # conservation check, not a substitute for source density identity.
        if c.observation.precision is not TimePrecision.QUANTIZED:
            for p in res.paths:
                if p.method=='BOX':
                    ll=hh=F(0)
                    for z in res.boxes:
                        if z.region_id==p.region_id:
                            ll+=(z.hi-z.lo)*p.weight*z.proof.lo
                            hh+=(z.hi-z.lo)*p.weight*z.proof.hi
                    require(ll<=p.r2_mass.hi and hh>=p.r2_mass.lo,'pointwise integral vs source')
        # Independently compute aggregate inputs to risk, never trust reported cells.
        from verify_r3.risk import DensityCell,BoundDensityCell,MassCell
        unknown=sum_interval([r2.ledger.frontier_mass]+[
            p.r2_mass for p in res.paths if p.method=='UNRESOLVED' and tree.byid[p.region_id].phase!='FRONTIER'],F(1))
        if c.observation.precision is TimePrecision.QUANTIZED:
            if not r2.finite_projection:return res.cells==res.atoms==() and res.unresolved==Interval(F(0),F(1))
            ag={}
            for x in r2.contributions:
                if x.unit is None:continue
                p=path_map[x.region_id];v=Interval(x.lower,x.upper);u=x.unit
                if p.method in ('EXACT','RANK') and u.kind is UnitKind.BIN:
                    z=F(0)
                    for s in p.certificate.pieces:
                        a=max(s.lo,u.lo);b=min(s.hi,u.hi)
                        if b>a:z+=integ(s.coefficients,a,b)*p.weight
                    require(v.lo<=z<=v.hi,'bin mass source mismatch');v=Interval(z,z)
                ag.setdefault((u,x.class_id),[]).append((v,evidence_sha((x,p))))
            cells=[]
            for u in sorted({k[0] for k in ag},key=repr):
                a=ag.get((u,Class.H0),[]);b=ag.get((u,Class.H1),[])
                cells.append(MassCell(u,sum_interval((v for v,h in a),F(1)),sum_interval((v for v,h in b),F(1)),ref_tuple(h for v,h in a+b)))
            require(tuple(cells)==res.cells and res.atoms==() and unknown==res.unresolved,'discrete observed aggregate')
            return True
        atom={}
        for p in res.paths:
            if p.method=='R2_MASS':
                kind={'WORD':UnitKind.WORD,'MISSING_TIME':UnitKind.MISSING,'AFFINE_TIME_WORD':UnitKind.ATOM}[p.kind]
                u=ObservationUnit(kind,word=p.word,value=p.affine.offset if kind is UnitKind.ATOM else None)
                atom.setdefault((u,p.class_id),[]).append(p)
        atoms=[]
        for u in sorted({k[0] for k in atom},key=repr):
            a=atom.get((u,Class.H0),[]);b=atom.get((u,Class.H1),[])
            atoms.append(MassCell(u,sum_interval((p.r2_mass for p in a),F(1)),sum_interval((p.r2_mass for p in b),F(1)),ref_tuple(evidence_sha(p) for p in a+b)))
        cells=[]
        for w,pts in sorted(grids.items(),key=lambda t:repr(t[0])):
            for a,b in zip(pts,pts[1:]):
                refs=[];has_box=False;cls={}
                for cl in (Class.H0,Class.H1):
                    coef={};bb=[]
                    for p in res.paths:
                        if p.word!=w or p.class_id is not cl:continue
                        if p.method=='BOX':
                            z=boxmap[p.region_id,a,b];has_box=True
                            bb.append(Interval(p.weight*z.proof.lo,p.weight*z.proof.hi));refs.append(evidence_sha(z))
                        elif p.method in ('EXACT','RANK'):
                            refs.append(evidence_sha(p))
                            for z in p.certificate.pieces:
                                if z.lo<=a and b<=z.hi:
                                    for k,v in enumerate(z.coefficients):coef[k]=coef.get(k,F(0))+v*p.weight
                                else:require(max(a,z.lo)>=min(b,z.hi),'uncovered polynomial break')
                    deg=max((k for k,v in coef.items() if v),default=0)
                    cls[cl]=(tuple(coef.get(k,F(0)) for k in range(deg+1)),bb)
                u=ObservationUnit(UnitKind.DENSITY_INTERVAL,word=w,lo=a,hi=b)
                a0,bb0=cls[Class.H0];a1,bb1=cls[Class.H1];refs=ref_tuple(refs)
                if has_box:
                    vv=[]
                    for poly,bb in ((a0,bb0),(a1,bb1)):
                        rng=polynomial_range(poly,a,b)
                        vv.append(sum_interval(bb+[Interval(max(F(0),rng.lower),rng.upper)]))
                    cells.append(BoundDensityCell(u,*vv,refs))
                else:cells.append(DensityCell(u,a0,a1,refs))
        require(tuple(cells)==res.cells and tuple(atoms)==res.atoms and unknown==res.unresolved,'observation aggregate differs')
        return True
    except Exception:
        return False
