"""Independent support Bc and common-observation certificate checks.
No probability mass, risk threshold or vP. Results are scoped to the declared
policy; actual provenance and domain status are reported separately.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from core.contracts import (Affine,Constraint,Class,Termination,Tri,SupportCertificate,
 ObsDimension,TimePrecision, DomainState,evidence_sha)
from .tree_checker import verify_tree, evala, aff,lin,add
from .exact_feasibility import feasible,verify_result
from .concrete_replay import ReplayPolicy,verify_region_witness

@dataclass(frozen=True)
class QueryEvidence:
    node_ids:tuple
    purpose:str
    constraints:tuple
    variables:tuple
    result:object
    replay:object|None

@dataclass(frozen=True)
class SupportOutcome:
    certificate:SupportCertificate
    scope:str
    checks:tuple
    verification:object
    pair_state:str
    pair_checks:tuple
    reasons:tuple
    domain_proof:object|None=None

def _solve(rows,vs):
    f=feasible(rows,vs)
    if f.status!='UNKNOWN' and not verify_result(rows,f,vs):raise ValueError('failed exact query proof')
    return f

def _replay(tree,n,w,end=None):
    pol=tree.policy;cp=ReplayPolicy(pol.legal_stop_markings,pol.completion_time_available,pol.termination_observable,pol.include_record_end_zero)
    if end is None and n.end_time is not None:end=evala(n.end_time,w)
    return verify_region_witness(tree.contract,n.region,w,policy=cp,end_time=end)

def _query(tree,n,purpose,extra=(),replay=False):
    r=n.region;vs=tuple(s.id for s in r.samples);rows=r.support_constraints+tuple(extra);f=_solve(rows,vs)
    rep=_replay(tree,n,f.witness) if replay and f.status=='FEASIBLE' else None
    return QueryEvidence((r.id,),purpose,rows,vs,f,rep)

def _rename(a,prefix):return Affine(a.offset,tuple((prefix+k,v) for k,v in a.terms))
def _rename_rows(cs,p):return tuple(Constraint(p+c.name,_rename(c.affine,p),c.relation) for c in cs)

def pair_search(tree,verification,*,max_queries=2000,max_bins=1024):
    c=tree.contract;p=tree.policy;obs=c.observation;checks=[];pending=verification.status!='PASS'
    if obs.map_id not in ('completion_time_continuous','external_word_first_completion_time','r1-word-only','r1-time-only','r1-word-time'):
        return 'PAIR_UNKNOWN',(),('OBSERVATION_MAP_NOT_IMPLEMENTED',)
    if p.termination_observable:
        return 'PAIR_UNKNOWN',(),('EXTERNAL_TERMINATION_VALUE_MAP_UNSPECIFIED',)
    if verification.status=='FAIL':return 'PAIR_UNKNOWN',(),('TREE_CHECK_FAILED',)
    h1=[n for n in tree.leaves if n.phase=='TERMINAL' and n.region.event_class is Class.H1 and n.region.first_completion is not None and n.record_complete]
    h0=[n for n in tree.leaves if n.phase=='TERMINAL' and n.region.event_class is Class.H0 and (n.region.first_completion is None or n.record_complete)]
    for a in h1:
        for b in h0:
            ar=a.region;br=b.region
            if ObsDimension.WORD in obs.dimensions:
                wa=tuple(x.observed_label for x in ar.history if x.observed_label is not None)
                wb=tuple(x.observed_label for x in br.history if x.observed_label is not None)
                if wa!=wb:continue
            va=ar.first_completion if p.completion_time_available and ObsDimension.TIME in obs.dimensions else None
            vb=br.first_completion if p.completion_time_available and ObsDimension.TIME in obs.dimensions else None
            if (va is None)!=(vb is None):continue
            vs=tuple('A:'+s.id for s in ar.samples)+tuple('B:'+s.id for s in br.samples)
            rows=_rename_rows(ar.support_constraints,'A:')+_rename_rows(br.support_constraints,'B:')
            rows+=(lin(_rename(ar.first_completion,'A:'),'<=',add(_rename(ar.first_fault,'A:'),aff(c.task.B_c)),'on-time-H1'),)
            groups=[()]
            if va is not None:
                aexpr=_rename(va,'A:');bexpr=_rename(vb,'B:')
                if obs.precision is TimePrecision.EXACT:groups=[(lin(aexpr,'==',bexpr,'shared-exact-time'),)]
                elif obs.precision is TimePrecision.QUANTIZED:
                    n0=(F(0)-obs.origin)//obs.width;n1=(c.task.horizon-obs.origin)//obs.width
                    if n1-n0+1>max_bins:
                        pending=True;continue
                    groups=[]
                    for i in range(n0,n1+1):
                        low=aff(obs.origin+i*obs.width);high=aff(obs.origin+(i+1)*obs.width)
                        groups.append((lin(low,'<=',aexpr,'A-bin-left'),lin(aexpr,'<',high,'A-bin-right'),
                                       lin(low,'<=',bexpr,'B-bin-left'),lin(bexpr,'<',high,'B-bin-right')))
                else:pending=True;continue
            for g in groups:
                if len(checks)>=max_queries:return 'PAIR_UNKNOWN',tuple(checks),('PAIR_QUERY_BUDGET',)
                rr=rows+g;f=_solve(rr,vs);rep=None
                if f.status=='UNKNOWN':pending=True
                if f.status=='FEASIBLE':
                    aw={s.id:f.witness['A:'+s.id] for s in ar.samples};bw={s.id:f.witness['B:'+s.id] for s in br.samples}
                    ra=_replay(tree,a,aw);rb=_replay(tree,b,bw)
                    if ra.observation is None or ra.observation!=rb.observation or ra.event_class is not Class.H1 or rb.event_class is not Class.H0 or ra.physical_violation is not False:
                        raise ValueError('joint pair witness fails independent observation/monitor replay')
                    rep=(ra,rb)
                q=QueryEvidence((ar.id,br.id),'support-common-observation',rr,vs,f,rep);checks.append(q)
                if rep is not None:return 'PAIR_EXISTS',tuple(checks),()
    return ('PAIR_UNKNOWN' if pending else 'PAIR_ABSENT'),tuple(checks),()

def analyze(tree,*,raw_bytes=None,policy_sources=None):
    """Compute support only from independently checked symbolic tree. Source
    qualification requires actual raw bytes and replayed archived policy.
    A caller-supplied boolean or DomainProof object never grants actual scope.
    """
    if tree.mode!='SUPPORT':raise ValueError('support requires closed-support tree')
    v=verify_tree(tree,semantic_sha=tree.contract.semantic_sha,expected_policy=tree.policy)
    c=tree.contract
    scope='CONDITIONAL_EXPLICIT_SCENARIO';domain_proof=None
    if raw_bytes is not None and policy_sources is not None:
        from .domain import resolve_pilot000_policy,certify_domain,recheck_domain_payload
        from verify_core.domain_checker import CLOCK_CONTRACT
        from core.r1.semantics import ReplayPolicy as SubjectPolicy
        resolved=resolve_pilot000_policy(raw_bytes,*policy_sources)
        expected=SubjectPolicy((),True,False,True,(resolved.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
        if tree.policy!=expected:raise ValueError('source replay policy differs from actual tree policy')
        d=certify_domain(c,raw_bytes=raw_bytes,clock_contract=CLOCK_CONTRACT,policy_resolution=resolved,policy_sources=policy_sources)
        recheck_domain_payload(c,d.payload,d.proof,raw_bytes=raw_bytes,clock_contract=CLOCK_CONTRACT,policy_resolution=resolved,policy_sources=policy_sources)
        domain_proof=d
        if d.proof.state is DomainState.PROVEN:scope='SOURCE_DOMAIN_CHECKED_C1_C2_LOCAL_QUALIFICATION'
    qs=[];violations=[];unresolved=[];reasons=[]
    if v.status=='FAIL':
        return SupportOutcome(SupportCertificate(c.semantic_sha,Tri.UNKNOWN,(),None,(evidence_sha(v),)),scope,(),v,'PAIR_UNKNOWN',(),v.reasons,domain_proof)
    # C2 unknown in an expanded node cannot be ignored to prove YES.
    if v.partition_passes!=len(tree.expansions) or v.reasons:
        unresolved.append(evidence_sha(('UNVERIFIED_PARTITION',v)))
    for n in tree.leaves:
        r=n.region
        if n.phase=='TIE_ZERO':raise ValueError('support tree must preserve ties as actual histories')
        if r.event_class is Class.H0:continue
        if n.phase=='FRONTIER':
            if r.event_class is Class.UNKNOWN:
                # No window fault yet: if already strictly beyond the window,
                # monotonicity proves no H1 continuation.
                q=_query(tree,n,'potential-future-H1',(lin(n.now,'<=',aff(c.task.H_psi),'window-still-open'),))
                qs.append(q)
                if q.result.status!='INFEASIBLE':unresolved.append(evidence_sha(q))
                continue
            if r.first_completion is not None:
                q=_query(tree,n,'completed-frontier-possible-violation',(lin(add(r.first_fault,aff(c.task.B_c)),'<',r.first_completion,'strictly-late'),))
                qs.append(q)
                if q.result.status=='INFEASIBLE':continue
                # If a frontier claims a boundary terminal already established
                # or has unknown feasibility, do not overstate prefix replay.
                if q.result.status=='FEASIBLE':
                    try:
                        rep=_replay(tree,n,q.result.witness)
                        if rep.physical_violation is True:
                            q=replace_query(q,rep);qs[-1]=q;violations.append(evidence_sha(q));continue
                    except Exception:pass
                unresolved.append(evidence_sha(q));continue
            q=_query(tree,n,'unfinished-frontier-possible-strict-overrun',(lin(add(r.first_fault,aff(c.task.B_c)),'<',n.now,'strictly-overdue'),));qs.append(q)
            if q.result.status=='FEASIBLE':
                try:
                    rep=_replay(tree,n,q.result.witness)
                    if rep.physical_violation is True:
                        q=replace_query(q,rep);qs[-1]=q;violations.append(evidence_sha(q));continue
                except Exception:pass
            unresolved.append(evidence_sha(q));continue
        # all complete records on support, including zero-volume boundaries
        if r.event_class is not Class.H1:
            unresolved.append(evidence_sha(('UNRESOLVED_TERMINAL_CLASS',r)));continue
        if r.first_completion is not None:
            q=_query(tree,n,'strict-Bc-violation',(lin(add(r.first_fault,aff(c.task.B_c)),'<',r.first_completion,'strictly-late'),),replay=True)
        else:
            q=_query(tree,n,'H1-real-noncompletion',replay=True)
        qs.append(q)
        if q.result.status=='FEASIBLE':
            if q.replay.physical_violation is True:violations.append(evidence_sha(q))
            else:raise ValueError('violation query witness is not violation')
        elif q.result.status=='UNKNOWN':unresolved.append(evidence_sha(q))
    # Independently checked actual violation takes precedence over partial
    # fronts. No positive universal assertion without checked coverage.
    if violations:
        cert=SupportCertificate(c.semantic_sha,Tri.NO,tuple(violations),None,tuple(dict.fromkeys(unresolved)))
    elif unresolved:
        cert=SupportCertificate(c.semantic_sha,Tri.UNKNOWN,(),None,tuple(dict.fromkeys(unresolved)))
    else:
        cert=SupportCertificate(c.semantic_sha,Tri.YES,(),evidence_sha((tree.run_key,v,tuple(qs))),())
    state,pairchecks,pairreason=pair_search(tree,v)
    return SupportOutcome(cert,scope,tuple(qs),v,state,pairchecks,tuple(reasons)+pairreason,domain_proof)

def replace_query(q,rep):
    return QueryEvidence(q.node_ids,q.purpose,q.constraints,q.variables,q.result,rep)
