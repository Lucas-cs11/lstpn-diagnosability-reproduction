"""Explicit native source-qualified decision source policy and independently qualified domain.
No recovery/defaulting of historical metadata. Uses fixed canonical mathematical contract/symbolic path and support contracts.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from hashlib import sha256
import base64,binascii
from core.contracts import *
from canonical_adapter import load,dumps,shape,strings,marking,require as rq,rat as parse_rat,integer,token,parse_raw
from core.r1.semantics import ReplayPolicy,explore
from core.r1.entry import graphs
from verify_core.domain_checker import CLOCK_CONTRACT
from verify_r1.domain import certify_domain,stable_hash,MAX_NODES,MAX_EDGES
from verify_r1.tree_checker import verify_tree
from verify_r1.support import analyze,pair_search

WIRE='p1-explicit-policy/v1'
TERMINALS=(Termination.COMPLETE,Termination.LEGAL_STOP,Termination.DEADLOCK,Termination.HORIZON)
SUPPORTED_MAPS={('word',):'r1-word-only',('time',):'r1-time-only',('word','time'):'r1-word-time'}

@dataclass(frozen=True)
class ExplicitDeclaration:
    legal_stop_markings:tuple[Marking,...]
    completion_time_available:bool
    include_record_end_zero:bool
    termination_marks:tuple[tuple[Termination,str|None],...]
    @property
    def termination_observable(self):return any(v is not None for _,v in self.termination_marks)
    def mark(self,status):
        if status not in TERMINALS:raise ValueError('computational frontier is not a physical observation')
        return dict(self.termination_marks)[status]

@dataclass(frozen=True)
class ExplicitSource:
    contract:CanonicalContract
    declaration:ExplicitDeclaration
    replay_policy:ReplayPolicy
    raw_sha:str
    legacy_raw:bytes
    policy_sha:str
    @property
    def joint_key(self):
        return evidence_sha((WIRE,self.contract.joint_key,self.declaration))
    @property
    def capability(self):
        return Capability.UNSUPPORTED if self.declaration.termination_observable else Capability.SUPPORTED

@dataclass(frozen=True)
class ExplicitDomainAssessment:
    source:ExplicitSource
    proof:DomainProof
    payload:dict
    obligations:tuple[str,...]
    structural_ready:bool

@dataclass(frozen=True)
class ExplicitQualification:
    domain:ExplicitDomainAssessment
    support_tree:object
    mass_tree:object
    support:object
    support_verification:object
    mass_verification:object
    support_graph:ProofGraph|None
    mass_graph:ProofGraph|None
    status:str

def _mark(x,arc=False):
    return Marking(tuple(marking(x,arc=arc).items()))
def _marks(xs,*,nonempty=False):
    rq(type(xs) is list and (bool(xs) or not nonempty),'marking list required')
    ms=tuple(_mark(x) for x in xs);rq(len(set(ms))==len(ms),'duplicate marking')
    return tuple(sorted(ms,key=lambda x:x.counts))
def _boolean(x):
    rq(type(x) is bool,'explicit bool required');return x
def _r(x):return parse_rat(x)
def parse_explicit(raw:bytes)->ExplicitSource:
    """Strict wrapper: exact fixed legacy original bytes plus policy.
    No reconstruction of historical policy from declarations on legacy bytes.
    This is a *new* declared mathematical source with a different identity.
    """
    d=load(raw)
    shape(d,('wire','legacy_raw_b64','legacy_raw_sha256','policy'),name='explicit source wrapper')
    rq(d['wire']==WIRE,'explicit policy source wire required')
    rq(type(d['legacy_raw_b64']) is str,'base64 bytes required')
    try:legacy=base64.b64decode(d['legacy_raw_b64'],validate=True)
    except (ValueError,binascii.Error) as ex:raise ValueError('invalid embedded source base64') from ex
    rq(base64.b64encode(legacy).decode()==d['legacy_raw_b64'],'noncanonical source base64')
    rq(sha256(legacy).hexdigest()==d['legacy_raw_sha256'],'embedded source digest mismatch')
    c=bridge_legacy(parse_raw(legacy))
    p=d['policy']
    shape(p,('legal_stop_markings','completion_time_available','include_record_end_zero','termination_marks'),name='explicit source policy')
    stop=_marks(p['legal_stop_markings'])
    rq(all({k for k,_ in q.counts}<=set(c.model.places) for q in stop),'legal stop marking references unknown place')
    rq(not set(stop)&set(c.task.completion_markings),'legal stop and completion marking must be distinct')
    rq(all(n<=c.task.k_bound for mk in stop for _,n in mk.counts),'legal stop marking violates declared place bound')
    term=p['termination_marks']
    shape(term,tuple(x.value for x in TERMINALS),name='terminal observation map')
    decl=ExplicitDeclaration(stop,_boolean(p['completion_time_available']),_boolean(p['include_record_end_zero']),
        tuple((x,None if term[x.value] is None else token(term[x.value])) for x in TERMINALS))
    rawsha=sha256(raw).hexdigest()
    binding=evidence_sha((WIRE,rawsha,c.source_raw_sha,c.semantic_sha,decl))
    policy=ReplayPolicy(stop,decl.completion_time_available,decl.termination_observable,decl.include_record_end_zero,
        (binding,),'SOURCE_EVIDENCE_PENDING_CHECK')
    return ExplicitSource(c,decl,policy,rawsha,legacy,binding)

def wrap_explicit(legacy_raw, *, legal_stop_markings,completion_time_available,include_record_end_zero,termination_marks):
    """Create newly declared source bytes without altering the embedded raw."""
    data=dict(wire=WIRE,legacy_raw_b64=base64.b64encode(legacy_raw).decode(),
        legacy_raw_sha256=sha256(legacy_raw).hexdigest(),
        policy=dict(legal_stop_markings=legal_stop_markings,completion_time_available=completion_time_available,
        include_record_end_zero=include_record_end_zero,termination_marks=termination_marks))
    raw=dumps(data)
    parse_explicit(raw)
    return raw

def certify_explicit(raw,*,max_nodes=MAX_NODES,max_edges=MAX_EDGES):
    """Source-bound sufficient domain proof. Structural failure stays unknown."""
    src=parse_explicit(raw);c=src.contract
    # fixed structural graph/law/rank certificate independently checked by
    # verify_core. Native source binding replaces exactly the two legacy-only
    # obligations; no other unresolved property can be excised.
    base=certify_domain(c,raw_bytes=src.legacy_raw,max_nodes=max_nodes,max_edges=max_edges,clock_contract=CLOCK_CONTRACT)
    legacy_only={'EXPLICIT_POLICY_EVIDENCE_NOT_VERIFIED','LEGAL_TERMINATION_POLICY_UNSPECIFIED','EXTERNAL_TERMINATION_OBSERVATION_UNSPECIFIED'}
    obligations=[x for x in base.obligations if x not in legacy_only]
    methods=list(base.proof.methods)+['WRAPPER_EXPLICIT_RAW_SOURCE','EXPLICIT_POLICY_SEMANTIC_BINDING']
    if src.capability is Capability.UNSUPPORTED:obligations.append('TERMINATION_MARK_PROJECTION_UNSUPPORTED_BY_FROZEN_C4')
    # Thesis qualification is the closed record-end convention. An alternative
    # explicit policy remains a conditional scenario; it is not mislabeled an
    # input satisfying the thesis assumptions.
    if c.task.B_d>0 and not src.declaration.include_record_end_zero:
        obligations.append('THESIS_CLOSED_RECORD_END_POLICY_NOT_SATISFIED')
    if not base.structural_ready and not obligations:obligations.append('STRUCTURAL_DOMAIN_UNPROVEN')
    graph=base.payload.get('graph')
    stop_results=tuple((m.counts, bool(graph is not None and any(tuple(sorted(x['marking'].items()))==m.counts for x in graph['markings']))) for m in src.declaration.legal_stop_markings)
    payload={'version':WIRE,'raw_sha256':src.raw_sha,'semantic_sha256':c.semantic_sha,'joint_key':c.joint_key,
        'wrapper_sha256':src.raw_sha,'embedded_raw_sha256':c.source_raw_sha,'r4_joint_key':src.joint_key,
        'policy_binding_sha256':src.policy_sha,'base_structural_payload':base.payload,'declaration_sha256':evidence_sha(src.declaration),
        'replay_policy_sha256':evidence_sha(src.replay_policy),'legal_stop_structural_membership':stop_results,
        'scope':'declared mathematical source only; no claim of historical or plant instrumentation',
        'bounds_caps':{'max_nodes':max_nodes,'max_edges':max_edges},
        'methods':methods,'obligations':obligations,
        'status':'DOMAIN_UNSUPPORTED' if src.capability is Capability.UNSUPPORTED else ('PROVEN' if base.structural_ready and not obligations else 'DOMAIN_UNPROVEN')}
    proof=DomainProof(c.semantic_sha,DomainState.PROVEN if payload['status']=='PROVEN' else DomainState.UNPROVEN,
        tuple(methods),(stable_hash(payload),),base.proof.place_bounds,base.proof.depth_bound,';'.join(obligations))
    return ExplicitDomainAssessment(src,proof,payload,tuple(obligations),base.structural_ready)

def resolve_explicit(raw_wrapper,**caps):
    """Returns fixed original source bytes, explicit replay policy, and tested domain proof.
    Inspect proof.state / payload.status; no affirmative result for unsupported.
    The nonlegacy identity is source.raw_sha, source.policy_sha, and source.joint_key.
    """
    a=certify_explicit(raw_wrapper,**caps)
    return a.source.legacy_raw,a.source.replay_policy,a

def verify_explicit_domain(raw,assessment):
    try:
        if type(assessment) is not ExplicitDomainAssessment:return False
        # Reparse original exact bytes, regenerate independent fixed B1/B2/T1/T2
        # graph and law proofs, compare every bound policy field and proof hash.
        caps=assessment.payload['bounds_caps']
        actual=certify_explicit(raw,**caps)
        return actual==assessment and actual.proof.state is DomainState.PROVEN
    except Exception:return False

def mark_for_node(source,node):
    if node.phase!='TERMINAL':raise ValueError('nonphysical terminal/frontier cannot be observation')
    return source.declaration.mark(node.region.termination)

def observation_for_node(source,node):
    """Map a complete *physical* region to a raw observation tuple.
    Continuous time remains its affine expression (not scalar evaluation).
    This is a mapper, not a C4 proof; check the region first.
    """
    if node.phase!='TERMINAL' or (node.region.first_completion is not None and not node.record_complete):
        raise ValueError('unresolved observation region')
    c=source.contract;r=node.region
    word=tuple(x.observed_label for x in r.history if x.observed_label is not None) if ObsDimension.WORD in c.observation.dimensions else None
    completion=r.first_completion if ObsDimension.TIME in c.observation.dimensions and source.declaration.completion_time_available else None
    return word,completion,mark_for_node(source,node)

def verify_tree_source(raw,tree,assessment):
    """Rebind the typed symbolic path and support tree to the exact explicit declaration and domain."""
    if not verify_explicit_domain(raw,assessment):return False
    src=assessment.source
    if tree.contract!=src.contract or tree.policy!=src.replay_policy:return False
    v=verify_tree(tree,semantic_sha=src.contract.semantic_sha,expected_policy=src.replay_policy)
    return v.status!='FAIL' and not v.reasons and v.partition_passes==len(tree.expansions) and tree.root_feasible.status=='FEASIBLE'

def qualify_explicit(raw,*,max_nodes=None,max_depth=None,max_splits=None):
    assessment=certify_explicit(raw)
    c=assessment.source.contract;p=assessment.source.replay_policy
    if not verify_explicit_domain(raw,assessment):
        return ExplicitQualification(assessment,None,None,None,None,None,None,None,assessment.payload['status'])
    limits=(c.budget.max_nodes if max_nodes is None else max_nodes,c.budget.max_depth if max_depth is None else max_depth,c.budget.max_splits if max_splits is None else max_splits)
    rq(all(type(x) is int for x in limits) and 1<=limits[0]<=c.budget.max_nodes and 1<=limits[1]<=c.budget.max_depth and 0<=limits[2]<=c.budget.max_splits,'exploration exceeds explicit source budget')
    opts=dict(zip(('max_nodes','max_depth','max_splits'),limits))
    sp=explore(c,p,'SUPPORT',**opts);mp=explore(c,p,'MASS',**opts)
    sv=verify_tree(sp,semantic_sha=c.semantic_sha,expected_policy=p);mv=verify_tree(mp,semantic_sha=c.semantic_sha,expected_policy=p)
    # symbolic path and support analyze establishes Bc independently even with observable terminal
    # marks, but pair_search deliberately remains PAIR_UNKNOWN unless its
    # observation map is independently extended. Do not promote it.
    support=analyze(sp)
    sg=graphs(sp,sv,assessment);mg=graphs(mp,mv,assessment)
    verified=verify_tree_source(raw,sp,assessment) and verify_tree_source(raw,mp,assessment)
    status=('QUALIFICATION_CHECKED' if sv.status==mv.status=='PASS' else 'PARTIAL') if verified else 'UNVERIFIED'
    return ExplicitQualification(assessment,sp,mp,support,sv,mv,sg,mg,status)

def verify_explicit_qualification(raw,q):
    """Independently recheck exact source and every existing C0/C1/C2 graph.
    Does not rerun candidate symbolic exploration or invoke a probability solver.
    """
    try:
        if type(q) is not ExplicitQualification or q.status not in ('QUALIFICATION_CHECKED','PARTIAL'):return False
        if not verify_explicit_domain(raw,q.domain):return False
        if not verify_tree_source(raw,q.support_tree,q.domain) or not verify_tree_source(raw,q.mass_tree,q.domain):return False
        c=q.domain.source.contract;p=q.domain.source.replay_policy
        actual_sv=verify_tree(q.support_tree,semantic_sha=c.semantic_sha,expected_policy=p)
        actual_mv=verify_tree(q.mass_tree,semantic_sha=c.semantic_sha,expected_policy=p)
        status='QUALIFICATION_CHECKED' if actual_sv.status==actual_mv.status=='PASS' else 'PARTIAL'
        if (actual_sv,actual_mv,status)!=(q.support_verification,q.mass_verification,q.status):return False
        if q.support_graph!=graphs(q.support_tree,actual_sv,q.domain) or q.mass_graph!=graphs(q.mass_tree,actual_mv,q.domain):return False
        return q.support==analyze(q.support_tree)
    except Exception:return False
