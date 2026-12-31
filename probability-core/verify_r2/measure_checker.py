"""Independent C3/C4 replay. Does not call path-probability mass producer.
Reconstruct source identity, query/coarse observation partitions and law
products; verify integration proofs, exact joint ledger and proof ownership.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from core.contracts import (Class,ObsDimension,TimePrecision,UnitKind,ObservationUnit,Affine,Constraint,
    CertifiedMeasure,MeasureKind,MeasureState,Interval,JointMeasureEnvelope,ObservationMeasure,
    ProofNode,ProofGraph,Stage,evidence_sha,bridge_legacy,DomainState)
from canonical_adapter import parse_raw
from core.r2.contracts import MeasureQuery,ProjectionProof,R2MeasureResult
from verify_r1.tree_checker import verify_tree
from verify_r1.partition_checker import check_partition,validate_checks
from verify_r1.domain import check_law,resolve_pilot000_policy,certify_domain,recheck_domain_payload
from verify_core.domain_checker import CLOCK_CONTRACT
from core.r1.semantics import ReplayPolicy
from .exact_mass import verify_exact
from .mass_bounds import verify_bounds
from .ledger import verify_ledger,verify_ledger_result

class R2CheckError(Exception):pass
def ck(b,m):
    if not b:raise R2CheckError(m)
def _row(expr,relation,value,sign,tag):
    # Independently build a linear row a - t <=0 or t - a <=0.
    return Constraint(tag,Affine(sign*(expr.offset-value),tuple((k,sign*v) for k,v in expr.terms)),relation)

def _source(tree,raw,policy_sources):
    ck(tree.contract==bridge_legacy(parse_raw(raw)),'actual input bytes do not recreate tree')
    if policy_sources is None:return 'CONDITIONAL_DECLARED_SCENARIO'
    policy=resolve_pilot000_policy(raw,*policy_sources)
    ck(tree.policy==ReplayPolicy((),True,False,True,(policy.sha,),'SOURCE_EVIDENCE_PENDING_CHECK'),'actual policy mismatch')
    d=certify_domain(tree.contract,raw_bytes=raw,clock_contract=CLOCK_CONTRACT,policy_resolution=policy,policy_sources=policy_sources)
    ck(d.proof.state is DomainState.PROVEN,'original source domain not proven')
    ck(recheck_domain_payload(tree.contract,d.payload,d.proof,raw_bytes=raw,clock_contract=CLOCK_CONTRACT,policy_resolution=policy,policy_sources=policy_sources)==d,'source recheck')
    return 'SOURCE_POLICY_REPLAYED_PILOT000'

def _eligible_projection(tree,max_bins):
    o=tree.contract.observation;p=tree.policy;leaves=tuple(n for n in tree.leaves if n.phase=='TERMINAL')
    if p.termination_observable:return False,'EXTERNAL_TERMINATION_VALUE_MAP_UNSPECIFIED'
    if o.map_id not in {'completion_time_continuous','external_word_first_completion_time','r1-word-only','r1-time-only','r1-word-time'}:
        return False,'OBSERVATION_MAP_NOT_IMPLEMENTED_R2'
    if any(n.region.first_completion is not None and not n.record_complete for n in leaves):return False,'INCOMPLETE_OBSERVATION_WINDOW_NOT_PROJECTED'
    if ObsDimension.TIME not in o.dimensions:return True,'FINITE_WORD'
    if not p.completion_time_available:return True,'FINITE_MISSING_TIME'
    if o.precision is TimePrecision.EXACT:
        if any(n.phase=='FRONTIER' for n in tree.leaves):return False,'EXACT_TIME_FRONTIER_MAY_CONTAIN_CONTINUOUS_OBSERVATION'
        return (False,'CONTINUOUS_TIME_PROJECTION_DEFERRED_R3') if any(n.region.first_completion is not None and bool(n.region.first_completion.terms) for n in leaves) else (True,'FINITE_EXACT_ATOMS')
    ck(o.precision is TimePrecision.QUANTIZED,'invalid precision')
    first=(F(0)-o.origin)//o.width;last=(tree.contract.task.horizon-o.origin)//o.width
    if o.origin+first*o.width<0:return False,'NEGATIVE_BIN_BOUND_NOT_SUPPORTED_BY_R0_UNIT'
    if last-first+1>max_bins:return False,'FINITE_OBSERVATION_BIN_BUDGET'
    return True,'FINITE_HALF_OPEN_BINS'

def _queries(tree,node,finite):
    r=node.region;o=tree.contract.observation;p=tree.policy
    vs=tuple(s.id for s in r.samples);refs=tuple(s.law_sha256 for s in r.samples);src=evidence_sha(r)
    # Build mathematical category and observation separately; this checker
    # never infers a word from a transition ID or an internal terminal label.
    if node.phase in ('FRONTIER','TIE_ZERO'):
        rows=[(node.phase,None,())]
    elif not finite:
        ck(node.phase=='TERMINAL' and r.event_class is not Class.UNKNOWN,'unresolved terminal class')
        rows=[('RESOLVED',None,())]
    else:
        ck(node.phase=='TERMINAL' and r.event_class is not Class.UNKNOWN,'terminal required')
        w=tuple(s.observed_label for s in r.history if s.observed_label is not None) if ObsDimension.WORD in o.dimensions else None
        if ObsDimension.TIME not in o.dimensions:u=ObservationUnit(UnitKind.WORD,word=w);rows=[('RESOLVED',u,())]
        elif not p.completion_time_available or r.first_completion is None:u=ObservationUnit(UnitKind.MISSING,word=w);rows=[('RESOLVED',u,())]
        elif o.precision is TimePrecision.EXACT:
            ck(not r.first_completion.terms,'nonconstant atom');u=ObservationUnit(UnitKind.ATOM,word=w,value=r.first_completion.offset);rows=[('RESOLVED',u,())]
        else:
            first=(F(0)-o.origin)//o.width;last=(tree.contract.task.horizon-o.origin)//o.width;rows=[]
            for j in range(first,last+1):
                lo=o.origin+j*o.width;hi=lo+o.width;u=ObservationUnit(UnitKind.BIN,word=w,lo=lo,hi=hi)
                # Half-open partition: left <= value < right.
                g=(_row(r.first_completion,'<=',lo,-1,'bin-closed-lower:'+str(j)),_row(r.first_completion,'<',hi,1,'bin-open-upper:'+str(j)))
                rows.append(('RESOLVED',u,g))
    out=tuple(MeasureQuery(r.id,evidence_sha((r.id,cat,u,guard)),r.event_class,u,cat,vs,refs,r.mass_constraints+guard,r.weight,src) for cat,u,guard in rows)
    cover=None
    if len(rows)>0 and rows[0][1] is not None and rows[0][1].kind is UnitKind.BIN:
        cover=check_partition(r.mass_constraints,tuple(z[2] for z in rows),vs,exclusive=True)
        ck(cover.status=='PASS' and validate_checks(cover),'independent finite projection partition failed')
    return ProjectionProof(r.id,out,cover)

def _envelope(result,c,ledger):
    if not result.finite_projection:ck(result.envelope is None,'class-only result claims joint observation envelope');return
    e=result.envelope;ck(type(e) is JointMeasureEnvelope,'missing finite envelope')
    ck((e.input_sha256,e.joint_key,e.q0,e.q1,e.frontier_mass,e.frontier_refs,e.complete)==
       (c.semantic_sha,c.joint_key,ledger.q0,ledger.q1,ledger.frontier_mass,ledger.frontier_refs,ledger.complete),'joint envelope ledger mismatch')
    ck(e.proof_ref==evidence_sha(('r2-joint-envelope',ledger,result.contributions)),'envelope proof identity')
    entries={(x.unit,x.class_id):x for x in e.cells}
    ck(len(entries)==len(e.cells)==len(ledger.cells),'duplicate or missing envelope cell')
    for a in ledger.cells:
        x=entries[(a.unit,a.class_id)];key=evidence_sha(('r2-cell/v1',a.unit,a.class_id))
        expected=CertifiedMeasure(c.semantic_sha,key,key,MeasureKind.MASS,
           MeasureState.EXACT if a.bounds.lo==a.bounds.hi else MeasureState.INTERVAL,a.bounds,evidence_sha(('r2-cell-aggregate',a)),'SUM_UNNORMALIZED_JOINT_MASS')
        ck(x.mass==expected and x.density is None and x.source_region_ids==a.source_region_ids,'cell value or source ownership mismatch')

def _graph(tree,v,result):
    g=result.graph;ck(type(g) is ProofGraph,'R2 proof graph absent')
    c=tree.contract;nodes=g.nodes;pos=0;kidparents={};c2=set()
    def expect(stage,rule,parents,payload):
        nonlocal pos
        want=ProofNode(c.semantic_sha,stage,rule,parents,evidence_sha(payload))
        ck(pos<len(nodes) and nodes[pos]==want,'proof stage/payload/ancestry mismatch '+rule);pos+=1
        return want.id
    root=expect(Stage.INPUT,'r2-bound-original-input/v1',(),(c,tree.policy,tree.run_key));kidparents[tree.root_id]=root
    verified=dict(v.proof_payloads)
    for ex in tree.expansions:
        a=expect(Stage.FIRING,'r1-independent-edge/v1',tuple(dict.fromkeys((root,kidparents.get(ex.node_id,root)))),ex.edges)
        p=verified[ex.node_id];ck(p.status=='PASS','graph cannot represent unverified parent')
        b=expect(Stage.PARTITION,'r1-independent-partition/v1',(a,),p);c2.add(b)
        for x in ex.edges:
            if x.child_id is not None:kidparents[x.child_id]=b
    by={}
    for x in result.contributions:by.setdefault(x.region_id,[]).append(x)
    mass=[]
    for p in result.projections:
        parent=kidparents[p.region_id]
        if parent not in c2:
            ck(p.region_id==tree.root_id,'mass without actual C2 ancestry');continue
        if p.exact_cover is not None:
            parent=expect(Stage.PARTITION,'r2-half-open-projection-cover/v1',(parent,),p);c2.add(parent)
        ids=[]
        for x in by[p.region_id]:
            md=expect(Stage.MASS,'r2-independent-product-law-mass/v1',(parent,),x);mass.append(md);ids.append(md)
        if result.finite_projection and any(x.category=='RESOLVED' for x in by[p.region_id]):
            expect(Stage.PROJECTION,'r2-finite-observation-projection/v1',tuple(ids),(p,tuple(by[p.region_id])))
    if result.finite_projection and mass:expect(Stage.PROJECTION,'r2-joint-mass-ledger/v1',tuple(mass),result.ledger)
    ck(pos==len(nodes),'extraneous C3-C7 or unmatched graph node')

@dataclass(frozen=True)
class R2Verification:
    status:str
    exact_count:int
    bounded_count:int
    projection_partitions:int
    source_scope:str
    reasons:tuple

def verify_measure(tree,raw,result,*,policy_sources=None,expected_requested_splits=None):
    exact=bounded=parts=0;scope='UNVERIFIED'
    try:
        ck(type(result) is R2MeasureResult and tree.mode=='MASS','typed mass tree and R2 result required')
        c=tree.contract;scope=_source(tree,raw,policy_sources)
        ck((result.input_sha256,result.source_raw_sha,result.joint_key,result.run_key,result.source_scope)==(c.semantic_sha,c.source_raw_sha,c.joint_key,tree.run_key,scope),'R2 input or policy scope mismatch')
        if expected_requested_splits is not None:ck(result.requested_splits==expected_requested_splits,'outer budget changed')
        ck(result.reserved_r1_splits==tree.used_splits and result.split_limit==c.budget.max_splits,'raw budget mismatch')
        v=verify_tree(tree,semantic_sha=c.semantic_sha,expected_policy=tree.policy)
        ck(v.status!='FAIL' and not v.reasons and v.partition_passes==len(tree.expansions) and tree.root_feasible.status=='FEASIBLE','R1 cover is not qualified')
        finite,reason=_eligible_projection(tree,result.max_bins)
        ck((finite,reason)==(result.finite_projection,result.projection_reason),'incorrect observation capability')
        ps=tuple(_queries(tree,n,finite) for n in tree.leaves)
        ck(ps==result.projections,'projection query, unit or cover differs')
        parts=sum(p.exact_cover is not None for p in ps)
        wanted=tuple(q for p in ps for q in p.queries)
        ck(len(wanted)==len(result.contributions) and len({q.key for q in wanted})==len(wanted),'duplicate/missing integration contribution')
        by=tree.byid;ct={t.id:t for t in c.model.transitions};used=0
        for q,a in zip(wanted,result.contributions):
            ck(q==a.query,'integration contribution bound to wrong region/unit')
            r=by[q.region_id].region
            ls=tuple(ct[x.transition_id].law for x in r.samples)
            ck(all(l is not None and check_law(l)['status']=='PROVEN' and s.law_sha256==evidence_sha(l) for s,l in zip(r.samples,ls)),'original law identity or qualification failed')
            ck(a.split_budget==result.effective_r2_splits-used,'global split accounting mismatch')
            if a.method=='EXACT':
                ck(a.exact_attempt_status=='EXACT' and a.certificate.status=='EXACT' and a.certificate.max_pieces==result.max_pieces,'exact method metadata')
                ck(verify_exact(q.variables,ls,q.constraints,a.certificate),'independent exact integral verification failed')
                lo,hi=a.certificate.lower,a.certificate.upper
                ck(a.used_splits==0,'exact integration may not fabricate adaptive splits');exact+=1
            else:
                ck(a.exact_attempt_status in ('UNKNOWN','UNSUPPORTED') and a.certificate.status in ('EXACT','BOUNDED') and a.certificate.splits==a.used_splits,'box method metadata')
                ck(verify_bounds(q.variables,ls,q.constraints,a.certificate,max_splits=a.split_budget),'independent box measure verification failed')
                lo,hi=a.certificate.lo,a.certificate.hi;bounded+=1
            ck(type(lo) is F and type(hi) is F and 0<=lo<=hi<=1,'law integral out of bounds')
            b=Interval(lo*q.weight,hi*q.weight)
            expected=CertifiedMeasure(c.semantic_sha,q.region_id,q.key,MeasureKind.MASS,MeasureState.EXACT if b.lo==b.hi else MeasureState.INTERVAL,b,evidence_sha((q,a.method,a.certificate)),a.method)
            ck(a.certified==expected,'joint event weighted mass/proof identity differs')
            if q.category=='TIE_ZERO':ck(b.hi==0,'tie hyperplane assigned positive mass')
            used+=a.used_splits
        ck(used==result.used_splits,'sum of actual subdivisions wrong')
        ledger=verify_ledger(tree,result.contributions,finite_projection=finite)
        ck(ledger==result.ledger and verify_ledger_result(tree,result.contributions,result.ledger,finite_projection=finite),'independent conservation/ledger check')
        _envelope(result,c,ledger);_graph(tree,v,result)
        ck(result.formal_solver_calls==0,'formal solver remains disabled')
        return R2Verification('PASS',exact,bounded,parts,scope,())
    except Exception as exc:
        return R2Verification('FAIL',exact,bounded,parts,scope,(type(exc).__name__+':'+str(exc),))
