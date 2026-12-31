"""Finite path-mass + finite observation projection producer. path-probability mass only.
symbolic path and support mass tree is the only input. Independent verifier reconstructs all queries.
"""
from fractions import Fraction as F
from core.contracts import (Class,Termination,ObsDimension,TimePrecision,UnitKind,
 ObservationUnit,Constraint,Affine,CertifiedMeasure,MeasureKind,MeasureState,Interval,
 evidence_sha)
from core.r1.semantics import ReplayPolicy
from verify_r1.tree_checker import verify_tree
from verify_r1.partition_checker import check_partition
from verify_r1.domain import check_law,resolve_pilot000_policy,certify_domain,recheck_domain_payload
from verify_core.domain_checker import CLOCK_CONTRACT
from .contracts import MeasureQuery,Contribution,ProjectionProof,R2MeasureResult

class MeasureError(ValueError):pass
def ck(b,m):
    if not b:raise MeasureError(m)

def _sources(tree,raw,policy_sources=None):
    from canonical_adapter import parse_raw
    from core.contracts import bridge_legacy
    ck(tree.contract==bridge_legacy(parse_raw(raw)),'tree does not match original request')
    pol=tree.policy
    if policy_sources is None:return 'CONDITIONAL_DECLARED_SCENARIO'
    resolution=resolve_pilot000_policy(raw,*policy_sources)
    expected=ReplayPolicy((),True,False,True,(resolution.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
    ck(pol==expected,'actual policy binding')
    d=certify_domain(tree.contract,raw_bytes=raw,clock_contract=CLOCK_CONTRACT,policy_resolution=resolution,policy_sources=policy_sources)
    from core.contracts import DomainState
    ck(d.proof.state is DomainState.PROVEN,'source domain not proven')
    recheck_domain_payload(tree.contract,d.payload,d.proof,raw_bytes=raw,clock_contract=CLOCK_CONTRACT,policy_resolution=resolution,policy_sources=policy_sources)
    return 'SOURCE_POLICY_REPLAYED_PILOT000'

def _laws(tree,region):
    t={t.id:t for t in tree.contract.model.transitions}
    ls=tuple(t[s.transition_id].law for s in region.samples)
    ck(all(law is not None and s.law_sha256==evidence_sha(law) for s,law in zip(region.samples,ls)),'law not bound to original activation')
    ck(all(check_law(l)['status']=='PROVEN' for l in ls),'unsupported or unproven law: cannot assert normalized mass')
    return ls

def _minus(a,b):
    t=dict(a.terms)
    for k,v in b.terms:t[k]=t.get(k,F(0))-v
    return Affine(a.offset-b.offset,tuple(sorted((k,v) for k,v in t.items() if v)))
def _const(v):return Affine(F(v))
def _guard(a,op,b,tag):return Constraint(tag,_minus(a,b),op)

def _projection_mode(tree,max_bins):
    c=tree.contract;o=c.observation;p=tree.policy
    if p.termination_observable:return False,'EXTERNAL_TERMINATION_VALUE_MAP_UNSPECIFIED'
    if o.map_id not in ('completion_time_continuous','external_word_first_completion_time','r1-word-only','r1-time-only','r1-word-time'):
        return False,'OBSERVATION_MAP_NOT_IMPLEMENTED_R2'
    terminal=[n for n in tree.leaves if n.phase=='TERMINAL']
    if any(n.region.first_completion is not None and not n.record_complete for n in terminal):
        return False,'INCOMPLETE_OBSERVATION_WINDOW_NOT_PROJECTED'
    if ObsDimension.TIME not in o.dimensions:return True,'FINITE_WORD'
    if not p.completion_time_available:return True,'FINITE_MISSING_TIME'
    if o.precision is TimePrecision.EXACT:
        if any(n.phase=='FRONTIER' for n in tree.leaves):return False,'EXACT_TIME_FRONTIER_MAY_CONTAIN_CONTINUOUS_OBSERVATION'
        if any(n.region.first_completion is not None and n.region.first_completion.terms for n in terminal):
            return False,'CONTINUOUS_TIME_PROJECTION_DEFERRED_R3'
        return True,'FINITE_EXACT_ATOMS'
    ck(o.precision is TimePrecision.QUANTIZED,'unknown time precision')
    k0=(F(0)-o.origin)//o.width;k1=(c.task.horizon-o.origin)//o.width
    if o.origin+k0*o.width<0:return False,'NEGATIVE_BIN_BOUND_NOT_SUPPORTED_BY_R0_UNIT'
    if k1-k0+1>max_bins:return False,'FINITE_OBSERVATION_BIN_BUDGET'
    return True,'FINITE_HALF_OPEN_BINS'

def _leaf_queries(tree,n,finite):
    c=tree.contract;r=n.region;o=c.observation;p=tree.policy
    vs=tuple(s.id for s in r.samples);refs=tuple(s.law_sha256 for s in r.samples);regsha=evidence_sha(r)
    def mk(cat,unit,guard=()):
        part=evidence_sha((r.id,cat,unit,tuple(guard)))
        return MeasureQuery(r.id,part,r.event_class,unit,cat,vs,refs,r.mass_constraints+tuple(guard),r.weight,regsha)
    if n.phase=='FRONTIER':return (mk('FRONTIER',None),),None
    if n.phase=='TIE_ZERO':return (mk('TIE_ZERO',None),),None
    ck(n.phase=='TERMINAL' and r.event_class is not Class.UNKNOWN,'terminal class unresolved')
    if not finite:return (mk('RESOLVED',None),),None
    word=tuple(x.observed_label for x in r.history if x.observed_label is not None) if ObsDimension.WORD in o.dimensions else None
    if ObsDimension.TIME not in o.dimensions:return (mk('RESOLVED',ObservationUnit(UnitKind.WORD,word=word)),),None
    if not p.completion_time_available or r.first_completion is None:
        return (mk('RESOLVED',ObservationUnit(UnitKind.MISSING,word=word)),),None
    if o.precision is TimePrecision.EXACT:
        ck(not r.first_completion.terms,'continuous atom not constant')
        return (mk('RESOLVED',ObservationUnit(UnitKind.ATOM,word=word,value=r.first_completion.offset)),),None
    k0=(F(0)-o.origin)//o.width;k1=(c.task.horizon-o.origin)//o.width
    qs=[];gs=[]
    for i in range(k0,k1+1):
        lo=o.origin+i*o.width;hi=lo+o.width
        g=(_guard(_const(lo),'<=',r.first_completion,'bin-closed-lower:'+str(i)),
           _guard(r.first_completion,'<',_const(hi),'bin-open-upper:'+str(i)))
        qs.append(mk('RESOLVED',ObservationUnit(UnitKind.BIN,word=word,lo=lo,hi=hi),g));gs.append(g)
    coverage=check_partition(r.mass_constraints,tuple(gs),vs,exclusive=True)
    ck(coverage.status=='PASS','finite projection cover/disjointness not proven: '+coverage.reason)
    return tuple(qs),coverage

def measure(tree,raw,*,policy_sources=None,requested_splits=128,max_bins=128,max_pieces=4096):
    """Mass on original disjoint history regions. Finite bins when representable.
    Strict outer bounds after budget exhaustion, never numeric verdicts.
    """
    from verify_r2.exact_mass import integrate_exact
    from verify_r2.mass_bounds import integrate_bounds
    from verify_r2.ledger import verify_ledger
    from verify_r2.assemble import build_envelope,build_graph
    ck(type(requested_splits) is int and requested_splits>=0 and type(max_bins) is int and max_bins>0 and type(max_pieces) is int and max_pieces>0,'budget type')
    ck(tree.mode=='MASS','cannot integrate overlapping closed SUPPORT regions')
    scope=_sources(tree,raw,policy_sources)
    v=verify_tree(tree,semantic_sha=tree.contract.semantic_sha,expected_policy=tree.policy)
    ck(v.status!='FAIL' and not v.reasons and v.partition_passes==len(tree.expansions),'unverified R1 cover; may not integrate')
    ck(tree.root_feasible.status=='FEASIBLE','unproved root event')
    c=tree.contract;max_r2=min(requested_splits,c.budget.max_splits-tree.used_splits)
    ck(max_r2>=0,'raw split budget exceeded')
    finite,reason=_projection_mode(tree,max_bins)
    ps=[];contributors=[];used=0
    for n in tree.leaves:
        ls=_laws(tree,n.region)
        queries,pf=_leaf_queries(tree,n,finite);ps.append(ProjectionProof(n.region.id,queries,pf))
        for q in queries:
            exact=integrate_exact(q.variables,ls,q.constraints,max_pieces=max_pieces)
            left=max_r2-used
            if exact.status=='EXACT':
                method='EXACT';cert=exact;lo,hi=exact.lower,exact.upper;splits=0
            else:
                method='BOUNDS';cert=integrate_bounds(q.variables,ls,q.constraints,max_splits=left)
                ck(cert.status in ('EXACT','BOUNDED') and cert.lo is not None and cert.hi is not None,'no proven integral enclosure')
                lo,hi,splits=cert.lo,cert.hi,cert.splits
            ck(type(lo) is F and type(hi) is F and 0<=lo<=hi<=1 and 0<=splits<=left,'invalid integral result')
            used+=splits
            weighted=Interval(lo*q.weight,hi*q.weight)
            cm=CertifiedMeasure(c.semantic_sha,q.region_id,q.key,MeasureKind.MASS,MeasureState.EXACT if weighted.lo==weighted.hi else MeasureState.INTERVAL,weighted,evidence_sha((q,method,cert)),method)
            contributors.append(Contribution(q,method,exact.status,cert,left,splits,cm))
    ledger=verify_ledger(tree,tuple(contributors),finite_projection=finite)
    env=build_envelope(c,ledger,tuple(contributors)) if finite else None
    graph=build_graph(tree,v,tuple(ps),tuple(contributors),ledger,finite)
    return R2MeasureResult(c.semantic_sha,c.source_raw_sha,c.joint_key,tree.run_key,scope,finite,reason,tuple(ps),tuple(contributors),ledger,env,graph,used,requested_splits,max_r2,tree.used_splits,c.budget.max_splits,max_bins,max_pieces)
