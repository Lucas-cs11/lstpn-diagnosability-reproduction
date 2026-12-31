"""Independent source-qualified decision mathematical C6 gate, separate from execution receipts (C7).

The candidate cannot promote a mathematical preview to an original-source result
by supplying a status string, a hash-shaped reference, a Boolean, or a
structurally valid graph. The actual typed C0--C5 evidence is independently
replayed against the original request before using the single fixed canonical mathematical contract theorem.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from core.contracts import (Applicability,Tri,Verdict,ExecutionStatus,DomainState,
    Interval,DomainProof,SupportCertificate,RiskBoundCertificate,ProofNode,ProofGraph,
    Stage,digest,evidence_sha,bridge_legacy)
from core.decide import MathOutcome,evaluate_math
from core.r1.entry import Qualification
from core.r1.semantics import Tree
from core.r2.contracts import R2MeasureResult
from core.r3.projection import ProjectionResult
from verify_r3.risk import RiskResult,verify_risk_result
from verify_r3.projection_checker import verify_projection
from verify_r2.measure_checker import verify_measure
from verify_r1.tree_checker import verify_tree
from verify_r1.support import analyze
from verify_r1.domain import recheck_domain_payload,resolve_pilot000_policy
from verify_core.domain_checker import CLOCK_CONTRACT
from canonical_adapter import parse_raw

class C6Error(ValueError):
    pass
def ck(v,msg):
    if not v:raise C6Error(msg)

@dataclass(frozen=True)
class BudgetLedger:
    support_nodes:int
    mass_nodes:int
    support_splits:int
    mass_splits:int
    r2_splits:int
    projection_splits:int
    risk_splits:int
    max_nodes:int
    max_depth:int
    max_splits:int
    risk_split_cap:int
    @property
    def total_nodes(self):return self.support_nodes+self.mass_nodes
    @property
    def total_splits(self):
        return self.support_splits+self.mass_splits+self.r2_splits+self.projection_splits+self.risk_splits

@dataclass(frozen=True)
class MathC6Inputs:
    raw_sha:str
    input_sha:str
    joint_key:str
    projection_joint_key:str
    source_request_sha:str
    domain_proof:DomainProof
    original_domain_proof:DomainProof
    support_certificate:SupportCertificate
    q0:Interval
    q1:Interval
    risk_certificate:RiskBoundCertificate|None
    preview:MathOutcome
    budgets:BudgetLedger
    source_scope:str
    policy_ref:str|None
    eligible_source:bool
    graph:ProofGraph
    support_ref:str|None
    mass_refs:tuple
    projection_ref:str|None
    risk_ref:str|None

@dataclass(frozen=True)
class C6Result:
    raw_sha:str
    input_sha:str
    joint_key:str
    projection_joint_key:str
    source_request_sha:str
    domain_proof:DomainProof
    original_domain_proof:DomainProof
    support_certificate:SupportCertificate
    q0:Interval
    q1:Interval
    risk_certificate:RiskBoundCertificate|None
    preview:MathOutcome
    budgets:BudgetLedger
    source_scope:str
    policy_ref:str|None
    status:ExecutionStatus
    a_p:Applicability|None
    v_c:Tri|None
    v_p:Verdict|None
    pe:Interval|None
    gamma:Interval|None
    reason:str
    graph:ProofGraph
    decision_ref:str|None
    # C7 authority must be established separately by the actual subprocess.
    @property
    def is_conclusive(self):
        return self.decision_ref is not None and self.status is ExecutionStatus.CERTIFIED
    @property
    def is_formal_decision(self):
        return self.decision_ref is not None
    @property
    def sha(self):return evidence_sha(self)

def _check_r1_graph(tree,verification,domain,graph):
    """Verify original C0-C2 graph payloads rather than mere stage syntax."""
    ck(type(graph) is ProofGraph and graph.input_sha256==tree.contract.semantic_sha,
       'missing R1 proof graph or input mismatch')
    c=tree.contract
    root=ProofNode(c.semantic_sha,Stage.INPUT,'canonical+domain-scope/v1',(),
                   evidence_sha((c,tree.policy,domain.proof)))
    nodes=[root];parents={tree.root_id:root.id};payloads=dict(verification.proof_payloads)
    for e in tree.expansions:
        ck(e.node_id in parents,'R1 expansion parent missing')
        pa=tuple(dict.fromkeys((root.id,parents[e.node_id])))
        f=ProofNode(c.semantic_sha,Stage.FIRING,'independent-semantic-edge-replay/v1',
                    pa,evidence_sha(e.edges));nodes.append(f);last=f.id
        v=payloads.get(e.node_id)
        if v is not None and v.status=='PASS':
            p=ProofNode(c.semantic_sha,Stage.PARTITION,'independent-exact-region-partition/v1',
                        (f.id,),evidence_sha(v));nodes.append(p);last=p.id
        for x in e.edges:
            if x.child_id is not None:parents[x.child_id]=last
    ck(graph.nodes==tuple(nodes),'R1 graph payload or ancestry differs')

def _r1_counter(tree):
    """No exception for PARTIAL: count every represented proposed branch."""
    ck(type(tree) is Tree,'typed R1 tree required')
    splits=sum(max(0,len(ex.edges)-1) for ex in tree.expansions)
    ck(type(tree.used_splits) is int and tree.used_splits==splits,
       'R1 split counter differs from actual branch attempts')
    ck(all(len(n.region.history)<=tree.depth_limit for n in tree.nodes),
       'R1 depth counter exceeds bound')
    return splits

def _source_gate(raw,r1,policy_attestation,*,historical_archive,policy_sources,
                 source_postword,explicit_wrapper):
    """The only source promotion routes execute pinned internal verifiers."""
    t=r1.mass_tree;c=t.contract
    if policy_sources is not None:
        resolution=resolve_pilot000_policy(raw,*policy_sources)
        actual=recheck_domain_payload(c,r1.domain.payload,r1.domain.proof,
                 raw_bytes=raw,clock_contract=CLOCK_CONTRACT,
                 policy_resolution=resolution,policy_sources=policy_sources)
    else:
        resolution=None
        actual=recheck_domain_payload(c,r1.domain.payload,r1.domain.proof,
                 raw_bytes=raw,clock_contract=CLOCK_CONTRACT)
    if policy_attestation is not None:
        from verify_r4.policy_attestation import verify_attestation
        checked=verify_attestation(raw,c,t.policy,r1.domain,policy_attestation,
            historical_archive=historical_archive,policy_sources=policy_sources,
            source_postword=source_postword,explicit_wrapper=explicit_wrapper)
        ck(checked==policy_attestation and type(checked) is not bool,
           'policy attestation was not independently rebound')
        ck(actual.structural_ready,'unproved structural/mass domain')
        digest(checked.proof_ref)
        ck(type(checked.source_scope) is str and bool(checked.source_scope),
           'actual source scope missing')
        # All non-policy obligations must be absent from the independent
        # domain proof. The attestation must establish policy, not waive
        # clocks, law, boundedness or original input.
        allowed={'LEGAL_TERMINATION_POLICY_UNSPECIFIED',
                 'EXTERNAL_TERMINATION_OBSERVATION_UNSPECIFIED',
                 'EXPLICIT_POLICY_EVIDENCE_NOT_VERIFIED'}
        ck(set(actual.obligations)<=allowed,'unproved non-policy domain obligation')
        digest(checked.formal_joint_key);digest(checked.request_sha)
        if checked.source_scope=='FROZEN_CORRECTED_ORIGINAL100_SOURCE_POLICY':
            from verify_r4.policy_attestation import DEFAULT_ARCHIVE
            from verify_r4.original100_policy_checker import verify_completed_policy_trees
            archive=historical_archive if historical_archive is not None else DEFAULT_ARCHIVE
            ck(verify_completed_policy_trees(raw,archive,checked.resolution,
                      r1.support_tree,r1.mass_tree),
               'historical observation policy equivalence needs complete support and MASS trees')
        if checked.source_scope=='ARCHIVED_BPOST_Q1_SOURCE_POLICY_AND_COMPLETE_RECORDS':
            from verify_r4.bpost_policy import verify_bpost_policy_trees,DEFAULT_ARCHIVE as BPOST_ARCHIVE
            ck(source_postword and verify_bpost_policy_trees(raw,BPOST_ARCHIVE,checked.resolution,r1.support_tree,r1.mass_tree),
                'archived Bpost requires independently complete post-completion records')
        return actual,True,checked.source_scope,checked.proof_ref,checked.formal_joint_key,checked.request_sha
    if resolution is not None and actual.proof.state is DomainState.PROVEN:
        ck(not source_postword,'PILOT intrinsic map cannot silently become another source map')
        p=t.policy
        policy_key=evidence_sha(('r4-policy/v1',p.legal_stop_markings,p.completion_time_available,
                                 p.termination_observable,p.include_record_end_zero,c.observation.map_id))
        formal_joint=evidence_sha(('r4-formal-joint/v1',c.joint_key,policy_key))
        return actual,True,'SOURCE_DOMAIN_CHECKED_PILOT000',resolution.sha,formal_joint,c.source_raw_sha
    return actual,False,'CONDITIONAL_EXPLICIT_SCENARIO',None,None,c.source_raw_sha

def _combine_graph(c,raw,support_graph,r2_graph,support,projection,risk,cert,
                   domain,composite_domain,eligible,scope,policy_ref,budgets,formal_joint,request_sha):
    """Build one canonical graph from independently verified actual payloads.
    Existing verified symbolic path and support/path-probability mass nodes are re-rooted, preserving stage/dependency
    structure, with a new C0 that binds source/domain and global budgets.
    """
    inp=c.semantic_sha
    root=ProofNode(inp,Stage.INPUT,
        'r4-original-source-domain/v1' if eligible else 'r4-conditional-input-domain/v1',
        (),evidence_sha((c,c.source_raw_sha,request_sha,projection.joint_key,formal_joint,
                       domain.proof,composite_domain,scope,policy_ref,budgets)))
    nodes=[root]
    def import_graph(graph,tag):
        idx={graph.nodes[0].id:root.id};inserted=[]
        for old in graph.nodes[1:]:
            new=ProofNode(inp,old.stage,tag+old.rule_id,
                          tuple(idx[x] for x in old.parents),old.payload_sha256)
            idx[old.id]=new.id;nodes.append(new);inserted.append(new)
        return tuple(inserted)
    sn=import_graph(support_graph,'support/')
    sm=tuple(n.id for n in sn if n.stage in (Stage.FIRING,Stage.PARTITION))
    sref=None
    if sm:
        s=ProofNode(inp,Stage.FIRING,'r4-independent-support-monitor/v1',sm,
                    evidence_sha((support.certificate,support.checks,support.scope,
                                  support.verification)))
        nodes.append(s);sref=s.id
    mn=import_graph(r2_graph,'mass/')
    massids=tuple(n.id for n in mn if n.stage is Stage.MASS)
    pref=rref=None
    if massids:
        p=ProofNode(inp,Stage.PROJECTION,'r4-rechecked-R3-projection/v1',massids,
                    evidence_sha(projection));nodes.append(p);pref=p.id
        if cert is not None:
            z=ProofNode(inp,Stage.RISK,'r4-rechecked-raw-spec-risk/v1',(pref,),
                        evidence_sha((c.decision,risk,cert)))
            nodes.append(z);rref=z.id
    return ProofGraph(inp,tuple(nodes)),sref,massids,pref,rref

def check_math_c6(raw,r1,r2,projection,risk,*,policy_sources=None,
                  source_postword=False,expected_projection_splits=256,
                  expected_risk_splits=128,root_budget=128,
                  expected_r2_splits=None,policy_attestation=None,
                  historical_archive=None,explicit_wrapper=None):
    """Strict input and mathematical replay. May be used without any actual
    archived policy, in which case only a conditional preview is available.
    No caller-provided graph or status can substitute for independent checks.
    """
    ck(type(raw) is bytes and type(r1) is Qualification and
       type(r2) is R2MeasureResult and type(projection) is ProjectionResult and
       type(risk) is RiskResult,'typed raw/C0-C5 evidence required')
    ck(type(source_postword) is bool,'source projection flag')
    ck(type(expected_projection_splits) is int and expected_projection_splits>=0 and
       type(expected_risk_splits) is int and expected_risk_splits>=0 and
       type(root_budget) is int and root_budget>=0,'integer proof budgets')
    ck(expected_r2_splits is None or type(expected_r2_splits) is int and expected_r2_splits>=0,
       'invalid R2 requested split budget')
    c=bridge_legacy(parse_raw(raw));st,mt=r1.support_tree,r1.mass_tree
    ck(type(st) is type(mt) is Tree and st.mode=='SUPPORT' and mt.mode=='MASS' and
       c==st.contract==mt.contract and st.policy==mt.policy,
       'raw request, support and mass semantic identities differ')
    ck(r1.raw_sha256==c.source_raw_sha and r1.formal_solver_calls==0,
       'R1 qualification or raw digest differs')
    dom,eligible,scope,pref,formal_joint,request_sha=_source_gate(raw,r1,policy_attestation,
        historical_archive=historical_archive,policy_sources=policy_sources,
        source_postword=source_postword,explicit_wrapper=explicit_wrapper)
    # Bc is a closed-support fact. Never derive it from mass/risk or a claimed
    # Boolean. For advanced actual-policy attestation the same declared
    # scenario is rechecked and the attestation independently binds it.
    sup=analyze(st,raw_bytes=raw if policy_sources is not None else None,
                policy_sources=policy_sources)
    mv=verify_tree(mt,semantic_sha=c.semantic_sha,expected_policy=mt.policy)
    ck(sup==r1.support and mv==r1.mass_verification and
       'FAIL' not in (sup.verification.status,mv.status),
       'independent support or MASS semantics mismatch')
    rs='PARTIAL' if 'PARTIAL' in (sup.verification.status,mv.status) else 'QUALIFICATION_CHECKED'
    ck(r1.status==rs,'R1 status inconsistent')
    _check_r1_graph(st,sup.verification,dom,r1.support_graph)
    _check_r1_graph(mt,mv,dom,r1.mass_graph)
    ss,ms=_r1_counter(st),_r1_counter(mt)
    ck(len(st.nodes)+len(mt.nodes)<=c.budget.max_nodes,
       'aggregate SUPPORT + MASS node budget exceeded')
    ck(ss+ms<=c.budget.max_splits,'aggregate R1 split budget exceeded')
    checked2=verify_measure(mt,raw,r2,policy_sources=policy_sources,
             expected_requested_splits=expected_r2_splits if expected_r2_splits is not None else r2.requested_splits)
    ck(checked2.status=='PASS','C3 independently checked measure rejected: '+repr(checked2.reasons))
    ck(verify_projection(mt,r2,raw,projection,
         expected_splits=expected_projection_splits,source_postword=source_postword),
       'C4 independently checked source projection rejected')
    if scope=='ARCHIVED_BPOST_Q1_SOURCE_POLICY_AND_COMPLETE_RECORDS':
        ck(source_postword and projection.source_map is not None and projection.source_map.complete and projection.unresolved.hi==0 and
           projection.joint_key==policy_attestation.resolution.payload['r3_source_joint_key'] and
           projection.source_map.source_policy_ref==policy_attestation.resolution.payload['r3_source_policy_ref'],
           'source Bpost C4 must represent full actual joint map')
    before=ss+ms+r2.used_splits+projection.r3_splits
    cap=min(expected_risk_splits,c.budget.max_splits-before)
    ck(cap>=0,'global SUPPORT/MASS/measure/projection split budget exceeded')
    p=c.decision
    priors=(p.pi0,p.pi1)
    ck(verify_risk_result(r2.ledger.q0,r2.ledger.q1,priors,p.delta,projection.cells,
           projection.atoms,projection.unresolved,risk,max_splits=cap,root_budget=root_budget),
       'C5 risk evidence fails raw-spec, normalized class, or split proof')
    budgets=BudgetLedger(len(st.nodes),len(mt.nodes),ss,ms,r2.used_splits,
            projection.r3_splits,risk.used_splits,c.budget.max_nodes,c.budget.max_depth,
            c.budget.max_splits,cap)
    ck(budgets.total_nodes<=budgets.max_nodes and budgets.total_splits<=budgets.max_splits,
       'global hard budget exceeded')
    cert=(RiskBoundCertificate(c.semantic_sha,projection.sha,p.pi0,p.pi1,p.delta,
          risk.pe,risk.gamma,risk.reliable,risk.unreliable,risk.unknown,evidence_sha(risk))
          if risk.applicability is Applicability.POSITIVE else None)
    preview=evaluate_math(risk.applicability,sup.certificate.vc,p.pi0,p.pi1,
                          p.epsilon,p.gamma,risk.pe,risk.gamma)
    effective_domain=dom.proof
    if eligible:
        effective_domain=DomainProof(c.semantic_sha,DomainState.PROVEN,
            tuple(dict.fromkeys(dom.proof.methods+('R4_POLICY_ATTESTED',))),
            tuple(dict.fromkeys(dom.proof.proof_refs+(pref,))),
            dom.proof.place_bounds,dom.proof.depth_bound,
            'independently checked static domain and actual source policy')
    graph,sref,massrefs,projref,rref=_combine_graph(c,raw,r1.support_graph,r2.graph,
             sup,projection,risk,cert,dom,effective_domain,eligible,scope,pref,budgets,formal_joint,request_sha)
    return MathC6Inputs(c.source_raw_sha,c.semantic_sha,formal_joint or projection.joint_key,
           projection.joint_key,request_sha,effective_domain,dom.proof,
           sup.certificate,risk.q0,risk.q1,cert,preview,budgets,scope,pref,eligible,
           graph,sref,massrefs,projref,rref)

def check_c6(raw,r1,r2,projection,risk,**kwargs):
    x=check_math_c6(raw,r1,r2,projection,risk,**kwargs)
    status=ExecutionStatus.DOMAIN_UNPROVEN
    reason='actual source policy/domain not independently established; conditional preview only'
    ap=vc=vp=pe=gamma=decision_ref=None
    graph=x.graph
    if x.eligible_source:
        status=ExecutionStatus.RESOURCE_LIMIT
        reason='source certified but actual proof ancestry or computational coverage incomplete'
        if x.support_ref is not None and x.mass_refs and x.projection_ref is not None:
            ap,vc,vp=x.preview.a_p,x.preview.v_c,x.preview.v_p
            pe,gamma=risk.pe,risk.gamma
            ck((ap is Applicability.POSITIVE)==(x.risk_ref is not None),
               'positive applicability requires C5 ancestry')
            if ap is not Applicability.UNKNOWN and vp is not Verdict.UNKNOWN:
                status=ExecutionStatus.CERTIFIED
                reason=x.preview.reason
            else:
                reason='valid bounded evidence; nondefinitive result under current limits'
            c=r1.mass_tree.contract
            parents=(x.support_ref,x.risk_ref or x.projection_ref)
            payload=(c.decision,x.preview,x.q0,x.q1,x.support_certificate,
                      x.risk_certificate,risk.pe,risk.gamma,evidence_sha(risk),status,
                      x.source_scope,x.policy_ref,x.joint_key,x.projection_joint_key,
                      x.source_request_sha,x.budgets)
            n=ProofNode(x.input_sha,Stage.DECISION,'r4-single-frozen-R0-decision/v1',
                        parents,evidence_sha(payload))
            graph=ProofGraph(x.input_sha,graph.nodes+(n,));decision_ref=n.id
    ck(all(n.stage is not Stage.EXECUTION for n in graph.nodes),'C7 forbidden in mathematical evidence')
    return C6Result(x.raw_sha,x.input_sha,x.joint_key,x.projection_joint_key,x.source_request_sha,
         x.domain_proof,x.original_domain_proof,x.support_certificate,
         x.q0,x.q1,x.risk_certificate,x.preview,x.budgets,x.source_scope,x.policy_ref,status,
         ap,vc,vp,pe,gamma,reason,graph,decision_ref)

def verify_c6(raw,r1,r2,projection,risk,result,**kwargs):
    """Reconstruct independently from actual raw and C0-C5 transport."""
    try:
        return type(result) is C6Result and result==check_c6(raw,r1,r2,projection,risk,**kwargs)
    except Exception:
        return False
