"""Independent mathematical certificate replay for exact declared requests."""
from pathlib import Path
from hashlib import sha256
from core.contracts import (ExecutionStatus,Stage,ProofGraph,ProofNode,bridge_legacy,evidence_sha,DomainState)
from core.r4.entry import FormalResult
from verify_r4.explicit_policy import parse_explicit
from verify_r4.c6 import verify_c6
from canonical_adapter import parse_raw,load
ROOT=Path(__file__).resolve().parent
def ck(b,m):
    if not b:raise ValueError(m)
def expected_graph(result,rec):
    if result is None or result.c6 is None or result.c6.decision_ref is None or result.status!=rec.receipt.status:
        return None
    if result.c6.status not in (ExecutionStatus.CERTIFIED,ExecutionStatus.RESOURCE_LIMIT):return None
    c=result.c6
    ck(c.graph.nodes and c.graph.nodes[-1].id==c.decision_ref and c.graph.nodes[-1].stage is Stage.DECISION,'C6 graph final node')
    n=ProofNode(c.input_sha,Stage.EXECUTION,'r4-actual-supervised-process/v1',(c.decision_ref,),
               evidence_sha((rec.receipt,result.result_sha,result.request_sha,result.underlying_raw_sha)))
    return ProofGraph(c.input_sha,c.graph.nodes+(n,))
def verify_result(request,result):
    ck(type(result) is FormalResult and sha256(request).hexdigest()==result.request_sha and result.stage=='C0_C6','child result binding')
    if result.c6 is None:
        ck(result.status not in (ExecutionStatus.CERTIFIED,ExecutionStatus.MATH_ONLY),'no C6 no certified decision')
        return True
    body=load(request);ck(body.get('wire')=='p1-explicit-policy/v1','explicit declared request required');wr=request
    raw=parse_explicit(request).legacy_raw
    c=bridge_legacy(parse_raw(raw));q=result.r1;m=result.r2;p=result.projection;r=result.risk
    ck(result.underlying_raw_sha==c.source_raw_sha and q.support_tree.contract==q.mass_tree.contract==c,'underlying source identity')
    ck(result.status==result.c6.status and result.reason==result.c6.reason and result.attestation is not None,'formal status/source attestation')
    # Actual default allocation is part of formal evaluator contract.
    nod=min(512,c.budget.max_nodes//2);sp=min(512,c.budget.max_splits//2)
    for t in (q.support_tree,q.mass_tree):
        ck((t.node_limit,t.split_limit,t.depth_limit)==(nod,sp,c.budget.max_depth),'R1 allocation drift')
        ck(t.used_splits==sum(max(0,len(e.edges)-1) for e in t.expansions),'actual R1 split accounting')
    left=c.budget.max_splits-q.support_tree.used_splits-q.mass_tree.used_splits
    r2cap=min(128,left//3);ck(m.requested_splits==r2cap,'R2 allocation drift')
    left-=m.used_splits;pc=min(256,left//2);ck(p.requested_splits==pc,'R3 allocation drift')
    ck(verify_c6(raw,q,m,p,r,result.c6,policy_attestation=result.attestation,
          historical_archive=None,
          explicit_wrapper=wr,source_postword=(p.source_map is not None),expected_projection_splits=pc,expected_r2_splits=r2cap,
          expected_risk_splits=128,root_budget=128),'independent C0-C6 recheck failed')
    ck(result.c6.source_request_sha==result.request_sha and result.c6.joint_key==result.attestation.formal_joint_key,
       'formal source key')
    if result.status is ExecutionStatus.CERTIFIED:
        ck(result.c6.domain_proof.state is DomainState.PROVEN and result.c6.decision_ref is not None,'certified without composite domain/C6')
    return True

