"""symbolic path and support qualification entry only. fixed canonical mathematical contract formal solve stays NOT_IMPLEMENTED."""
from dataclasses import dataclass
from core.contracts import bridge_legacy, evidence_sha, ProofGraph, ProofNode,Stage
from canonical_adapter import parse_raw
from .semantics import explore,ReplayPolicy
from verify_r1.tree_checker import verify_tree
from verify_r1.domain import certify_domain,resolve_pilot000_policy,PILOT_SHA
from verify_core.domain_checker import CLOCK_CONTRACT
from verify_r1.support import analyze

@dataclass(frozen=True)
class Qualification:
    raw_sha256:str
    domain:object
    support_tree:object
    mass_tree:object
    support:object
    mass_verification:object
    support_graph:object|None
    mass_graph:object|None
    status:str
    formal_solver_calls:int=0

def graphs(tree,verification,domain):
    """Bind evidence already independently checked. No C3-C6 or C7 solver proof.
    C1 payload is the ordered local edge proof; C2 stores actual exact checks.
    """
    if verification.status=='FAIL':return None
    c=tree.contract;root=ProofNode(c.semantic_sha,Stage.INPUT,'canonical+domain-scope/v1',(),evidence_sha((c,tree.policy,domain.proof)))
    nodes=[root];known={tree.root_id:root.id};proofs=dict(verification.proof_payloads)
    for x in tree.expansions:
        parents=tuple(dict.fromkeys((root.id,known.get(x.node_id,root.id))))
        f=ProofNode(c.semantic_sha,Stage.FIRING,'independent-semantic-edge-replay/v1',parents,evidence_sha(x.edges));nodes.append(f)
        v=proofs.get(x.node_id)
        if v is not None and v.status=='PASS':
            part=ProofNode(c.semantic_sha,Stage.PARTITION,'independent-exact-region-partition/v1',(f.id,),evidence_sha(v))
            nodes.append(part);pid=part.id
        else:pid=f.id
        for er in x.edges:
            if er.child_id is not None:known[er.child_id]=pid
    return ProofGraph(c.semantic_sha,tuple(nodes))

def qualify(raw,*,policy=None,policy_sources=None,max_nodes=128,max_depth=24,max_splits=128):
    """Explicit bounded symbolic path and support qualification with raw bytes and a declared policy.
    Legacy unknown cannot be supplied as implicit defaults. Source recovery
    is narrowly pinned to the original PILOT-000, not inferred for all models.
    """
    c=bridge_legacy(parse_raw(raw))
    if policy_sources is not None:
        resolution=resolve_pilot000_policy(raw,*policy_sources)
        actual=ReplayPolicy((),True,False,True,(resolution.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
        if policy is not None and policy!=actual:raise ValueError('source policy mismatch')
        policy=actual
        domain=certify_domain(c,raw_bytes=raw,clock_contract=CLOCK_CONTRACT,policy_resolution=resolution,policy_sources=policy_sources)
    else:
        if type(policy) is not ReplayPolicy:raise ValueError('explicit unresolved/derived scenario required')
        domain=certify_domain(c,raw_bytes=raw,clock_contract=CLOCK_CONTRACT)
    kwargs=dict(max_nodes=max_nodes,max_depth=max_depth,max_splits=max_splits)
    support=explore(c,policy,'SUPPORT',**kwargs);mass=explore(c,policy,'MASS',**kwargs)
    su=analyze(support,raw_bytes=raw if policy_sources is not None else None,policy_sources=policy_sources)
    mv=verify_tree(mass,semantic_sha=c.semantic_sha,expected_policy=policy)
    conditions=(su.verification.status,mv.status)
    result='FAIL' if 'FAIL' in conditions else ('PARTIAL' if 'PARTIAL' in conditions else 'QUALIFICATION_CHECKED')
    return Qualification(c.source_raw_sha,domain,support,mass,su,mv,graphs(support,su.verification,domain),graphs(mass,mv,domain),result)
