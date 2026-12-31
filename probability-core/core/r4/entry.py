"""source-qualified decision sole formal subject entry.

Only independently qualified source-policy/domain can obtain formal output.
canonical mathematical contract-observation projection and risk source stays fixed. This entry does not change a fixed historical
request, nor call a legacy solver. Time/CPU enforcement belongs to the actual
isolated process wrapper, whose receipt is required for formal experimental
acceptance; this function returns C0-C6 evidence only.
"""
from dataclasses import dataclass
from pathlib import Path
from fractions import Fraction as F
from hashlib import sha256
from canonical_adapter import parse_raw,InvalidInput,UnsupportedCapability,load
from core.contracts import bridge_legacy,ExecutionStatus,DomainState,evidence_sha
from core.r1.semantics import ReplayPolicy
from core.r1.entry import qualify
from core.r2.measure import measure
from core.r3.projection import project
from verify_r3.risk import evaluate_risk
from verify_r4.policy_attestation import make_attestation,DEFAULT_ARCHIVE

@dataclass(frozen=True)
class FormalResult:
    request_sha:str
    underlying_raw_sha:str|None
    status:ExecutionStatus
    reason:str
    attestation:object|None=None
    r1:object|None=None
    r2:object|None=None
    projection:object|None=None
    risk:object|None=None
    c6:object|None=None
    # No formal experiment status until parent process creates/verifies C7 receipt.
    stage:str='C0_C6'
    @property
    def result_sha(self):
        from core.r4.transport import proof_sha
        return proof_sha(self)

def ck(b,m):
    if not b:raise ValueError(m)
def split_count(tree):
    return sum(max(0,len(x.edges)-1) for x in tree.expansions)
def solve_subject_vnext(request:bytes,*,historical_archive=DEFAULT_ARCHIVE,
                        local_node_cap=512,local_split_cap=512,
                        projection_split_cap=256,risk_split_cap=128):
    """Fail closed. User-declared explicit wire or exact fixed original100 source.
    The historical archive is pinned and independently verified; arbitrary legacy
    request without evidence cannot be promoted by the caller."""
    rh=sha256(request).hexdigest();raw=request;explicit=None;postword=False
    try:
        o=load(request)
        if type(o) is dict and o.get('wire')=='p1-explicit-policy/v1':
            from verify_r4.explicit_policy import resolve_explicit,verify_explicit_domain
            raw,policy,assessment=resolve_explicit(request);explicit=request
            if assessment.payload['status']=='DOMAIN_UNSUPPORTED':
                return FormalResult(rh,sha256(raw).hexdigest(),ExecutionStatus.UNSUPPORTED,'explicit observation map outside qualified C4')
            if assessment.proof.state is not DomainState.PROVEN or not verify_explicit_domain(request,assessment):
                return FormalResult(rh,sha256(raw).hexdigest(),ExecutionStatus.DOMAIN_UNPROVEN,'explicit policy/domain not independently proved: '+str(assessment.obligations))
        elif rh=='1b0237da4a995ee1becb4857cc6281fca62a6d6920c5076a719748de0842e9da':
            from verify_r4.bpost_policy import resolve_bpost_policy
            resolution=resolve_bpost_policy(raw)
            policy=ReplayPolicy((),True,False,True,(resolution.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
            postword=True
        else:
            # Bidirectional source/receipt lookup for exact fixed original100.
            # An unrecognized raw request must not get a default source policy.
            c0=bridge_legacy(parse_raw(raw))
            from verify_r4.original100_policy import resolve_original100_policy
            resolution=resolve_original100_policy(raw,Path(historical_archive))
            policy=ReplayPolicy((),True,False,True,(resolution.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
        c=bridge_legacy(parse_raw(raw))
    except InvalidInput as e:return FormalResult(rh,None,ExecutionStatus.INVALID_INPUT,str(e))
    except UnsupportedCapability as e:return FormalResult(rh,None,ExecutionStatus.UNSUPPORTED,str(e))
    except (ValueError,FileNotFoundError,KeyError) as e:
        return FormalResult(rh,sha256(raw).hexdigest(),ExecutionStatus.DOMAIN_UNPROVEN,str(e))
    try:
        # True total resource accounting across the two search trees plus
        # downstream adaptive subdivision. Conservative symmetric prebudget.
        if c.budget.max_nodes<2:return FormalResult(rh,c.source_raw_sha,ExecutionStatus.RESOURCE_LIMIT,'two required roots exceed global node budget')
        nod=min(local_node_cap,c.budget.max_nodes//2)
        sp=min(local_split_cap,c.budget.max_splits//2)
        q=qualify(raw,policy=policy,max_nodes=nod,max_depth=c.budget.max_depth,max_splits=sp)
        if q.status=='FAIL':return FormalResult(rh,c.source_raw_sha,ExecutionStatus.INTERNAL_ERROR,'R1 independent proof failed',r1=q)
        for t in (q.support_tree,q.mass_tree):ck(t.used_splits==split_count(t),'unreconciled actual tree split counter')
        ck(len(q.support_tree.nodes)+len(q.mass_tree.nodes)<=c.budget.max_nodes,'global node cap')
        att=make_attestation(raw,c,policy,q.domain,historical_archive=historical_archive,explicit_wrapper=explicit,source_postword=postword)
        left=c.budget.max_splits-q.support_tree.used_splits-q.mass_tree.used_splits
        ck(left>=0,'global search split cap')
        # Exact integrations consume no adaptive splits; preserve residual for
        # the C4 and C5 refinement contracts. path-probability mass receives at most one third.
        r=measure(q.mass_tree,raw,requested_splits=min(128,left//3))
        left-=r.used_splits;ck(left>=0,'global mass cap')
        # Reserve at least half of the remaining budget for risk refinement.
        pc=min(projection_split_cap,left//2)
        p=project(q.mass_tree,r,raw,requested_splits=pc,source_postword=postword)
        left-=p.r3_splits;ck(left>=0,'global projection cap')
        rc=min(risk_split_cap,left)
        d=c.decision
        risk=evaluate_risk(r.ledger.q0,r.ledger.q1,(d.pi0,d.pi1),d.delta,p.cells,p.atoms,p.unresolved,max_splits=rc,root_budget=128)
        from verify_r4.c6 import check_c6
        result=check_c6(raw,q,r,p,risk,policy_attestation=att,historical_archive=historical_archive,
                        explicit_wrapper=explicit,source_postword=postword,expected_projection_splits=pc,expected_risk_splits=risk_split_cap,root_budget=128)
        return FormalResult(rh,c.source_raw_sha,result.status,result.reason,att,q,r,p,risk,result)
    except Exception as e:
        return FormalResult(rh,c.source_raw_sha,ExecutionStatus.INTERNAL_ERROR,type(e).__name__+': '+str(e))
