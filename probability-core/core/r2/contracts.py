"""path-probability mass measure-only extension. All timing/probability types come from fixed canonical mathematical contract.
No risk computation and no formal diagnosis are possible from these objects.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from core.contracts import (Class,ObservationUnit,Constraint,Interval,CertifiedMeasure,
 JointMeasureEnvelope,ProofGraph,digest,token,integer,require,evidence_sha)

@dataclass(frozen=True)
class MeasureQuery:
    region_id:str
    part_id:str
    class_id:Class
    unit:ObservationUnit|None
    category:str # RESOLVED terminal, FRONTIER unexpanded, TIE_ZERO boundary
    variables:tuple[str,...]
    law_refs:tuple[str,...]
    constraints:tuple[Constraint,...]
    weight:F
    source_region_sha:str
    def __post_init__(self):
        token(self.region_id);token(self.part_id);digest(self.source_region_sha)
        require(type(self.class_id) is Class,'class')
        require(self.unit is None or type(self.unit) is ObservationUnit,'unit')
        require(self.category in ('RESOLVED','FRONTIER','TIE_ZERO'),'category')
        require(type(self.variables) is tuple and len(set(self.variables))==len(self.variables),'distinct variables')
        for x in self.variables:token(x)
        require(type(self.law_refs) is tuple and len(self.law_refs)==len(self.variables),'law/sample binding')
        for x in self.law_refs:digest(x)
        require(type(self.constraints) is tuple and all(type(x) is Constraint and x.affine.variables<=set(self.variables) for x in self.constraints),'constraint variable identity')
        require(type(self.weight) is F and 0<self.weight<=1,'positive region weight')
        if self.category!='RESOLVED':require(self.unit is None,'unresolved/tie has no cell')
    @property
    def key(self):return evidence_sha(self)

@dataclass(frozen=True)
class Contribution:
    query:MeasureQuery
    method:str
    exact_attempt_status:str
    certificate:object
    split_budget:int
    used_splits:int
    certified:CertifiedMeasure
    def __post_init__(self):
        require(type(self.query) is MeasureQuery,'typed query')
        require(self.method in ('EXACT','BOUNDS'),'mass method')
        token(self.exact_attempt_status)
        integer(self.split_budget);integer(self.used_splits)
        require(self.used_splits<=self.split_budget,'integration budget')
        require(type(self.certified) is CertifiedMeasure,'typed mass evidence')
        require(self.certified.region_id==self.query.region_id and self.certified.query_key==self.query.key,'measure/query binding')
        require(self.certified.bounds is not None,'unknown normalization is not a probability bound')
    @property
    def region_id(self):return self.query.region_id
    @property
    def class_id(self):return self.query.class_id
    @property
    def unit(self):return self.query.unit
    @property
    def category(self):return self.query.category
    @property
    def lower(self):return self.certified.bounds.lo
    @property
    def upper(self):return self.certified.bounds.hi
    @property
    def proof_ref(self):return self.certified.proof_ref

@dataclass(frozen=True)
class ProjectionProof:
    region_id:str
    queries:tuple[MeasureQuery,...]
    exact_cover:object|None # independently checked partition for finite bins
    @property
    def sha(self):return evidence_sha(self)

@dataclass(frozen=True)
class R2MeasureResult:
    input_sha256:str
    source_raw_sha:str
    joint_key:str
    run_key:str
    source_scope:str
    finite_projection:bool
    projection_reason:str
    projections:tuple
    contributions:tuple[Contribution,...]
    ledger:object
    envelope:JointMeasureEnvelope|None
    graph:ProofGraph|None
    used_splits:int
    requested_splits:int
    effective_r2_splits:int
    reserved_r1_splits:int
    split_limit:int
    max_bins:int
    max_pieces:int
    formal_solver_calls:int=0
    def __post_init__(self):
        for s in (self.input_sha256,self.source_raw_sha,self.joint_key,self.run_key):digest(s)
        require(self.source_scope in ('SOURCE_POLICY_REPLAYED_PILOT000','CONDITIONAL_DECLARED_SCENARIO'),'unknown source scope')
        require(type(self.finite_projection) is bool,'projection flag')
        token(self.projection_reason)
        require(type(self.contributions) is tuple and all(type(x) is Contribution for x in self.contributions),'typed contributions')
        require(type(self.projections) is tuple,'projection tuple')
        for v in (self.used_splits,self.requested_splits,self.effective_r2_splits,self.reserved_r1_splits,self.split_limit):integer(v)
        integer(self.max_bins,1);integer(self.max_pieces,1)
        require(self.effective_r2_splits==min(self.requested_splits,self.split_limit-self.reserved_r1_splits),'effective split cap mismatch')
        require(self.used_splits<=self.effective_r2_splits and self.used_splits+self.reserved_r1_splits<=self.split_limit,'global split cap exceeded')
        require(self.used_splits==sum(c.used_splits for c in self.contributions),'split count mismatch')
        require(self.envelope is None or (self.finite_projection and type(self.envelope) is JointMeasureEnvelope),'finite envelope required')
        require(self.graph is None or type(self.graph) is ProofGraph,'proof graph')
        require(type(self.formal_solver_calls) is int and self.formal_solver_calls==0,'R2 has no formal solver')

