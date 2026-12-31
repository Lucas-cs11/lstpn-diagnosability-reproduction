"""canonical typed mathematical evidence contracts. Structural validity is NOT proof.

All arithmetic is exact rational. Objects are immutable; references are full
SHA-256 digests. A proof graph can be structurally valid without being verified.
No solver or formal certification exists in canonical.
"""
from __future__ import annotations
from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from fractions import Fraction as F
from hashlib import sha256
import json,re
from typing import Optional

SCHEMA_VERSION='p1-unified/r0-2'
HEX=re.compile(r'^[0-9a-f]{64}$')
RAT=re.compile(r'^[+-]?(?:[0-9]+(?:/[0-9]+|\.[0-9]+)?|\.[0-9]+)$')
class ContractError(ValueError): pass

def require(condition: bool, message: str):
    if condition is not True: raise ContractError(message)

def rat(x):
    if type(x) is int or type(x) is F: return F(x)
    if type(x) is str and RAT.fullmatch(x):
        try: return F(x)
        except (ValueError,ZeroDivisionError) as e: raise ContractError('invalid rational') from e
    raise ContractError('exact rational required; floats/bools forbidden')

def integer(x,minimum=0):
    require(type(x) is int and x>=minimum,f'integer >= {minimum} required');return x

def token(x):
    require(type(x) is str and bool(x) and x==x.strip(),'nonempty exact identifier required');return x

def digest(x):
    require(type(x) is str and HEX.fullmatch(x) is not None,'full lower-case SHA-256 required');return x

def choice(x,t): require(type(x) is t,f'{t.__name__} required');return x

def tup(x): require(type(x) is tuple,'immutable tuple required');return x

def hashes(x, unique=True):
    tup(x);[digest(y) for y in x]
    if unique:require(len(set(x))==len(x),'duplicate proof/reference')
    return x

def enum(x): return isinstance(x,Enum)

def encode(x):
    """Canonical transport for evidence values; type tags prevent collisions."""
    if type(x) is F:return {'$rational':str(x)}
    if enum(x):return {'$enum':type(x).__name__,'value':encode(x.value)}
    if is_dataclass(x):return {'$type':type(x).__name__,'fields':{f.name:encode(getattr(x,f.name)) for f in fields(x)}}
    if type(x) is tuple:return [encode(v) for v in x]
    if type(x) is dict:
        require(all(type(k) is str for k in x),'canonical keys must be strings');return {k:encode(v) for k,v in x.items()}
    if type(x) in (str,int,bool,type(None)):return x
    raise ContractError(f'unsupported evidence value: {type(x).__name__}')

def evidence_sha(x): return sha256(json.dumps(encode(x),ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

class Stage(str,Enum):
    INPUT='C0'; FIRING='C1'; PARTITION='C2'; MASS='C3'; PROJECTION='C4'; RISK='C5'; DECISION='C6'; EXECUTION='C7'
class DomainState(str,Enum):
    PROVEN='PROVEN'; UNPROVEN='DOMAIN_UNPROVEN'; VIOLATION='PROVEN_VIOLATION'
class Capability(str,Enum):
    UNPROVEN='CAPABILITY_UNPROVEN'; SUPPORTED='SUPPORTED_STATICALLY'; UNSUPPORTED='DOMAIN_UNSUPPORTED'; NOT_IMPLEMENTED='NOT_IMPLEMENTED'
class Tri(str,Enum): YES='1'; NO='0'; UNKNOWN='⊥'
class Applicability(str,Enum): POSITIVE='1'; ZERO_CLASS='0'; UNKNOWN='⊥'
class Verdict(str,Enum): YES='1'; NO='0'; UNKNOWN='⊥'; UNDEFINED='∅'
class ExecutionStatus(str,Enum):
    NOT_IMPLEMENTED='NOT_IMPLEMENTED'; INVALID_INPUT='INVALID_INPUT'; DOMAIN_UNPROVEN='DOMAIN_UNPROVEN'; UNSUPPORTED='DOMAIN_UNSUPPORTED'; RESOURCE_LIMIT='RESOURCE_LIMIT'; INTERNAL_ERROR='INTERNAL_ERROR'; MATH_ONLY='MATH_ONLY'; CERTIFIED='VALID_CERTIFIED'
class Termination(str,Enum): COMPLETE='z_c'; LEGAL_STOP='z_e'; DEADLOCK='z_d'; HORIZON='z_h'; FRONTIER='frontier'
class Class(str,Enum): H0='H0'; H1='H1'; UNKNOWN='UNKNOWN'
class MeasureKind(str,Enum): MASS='mass'; DENSITY='density'
class MeasureState(str,Enum): EXACT='exact_rational'; INTERVAL='certified_interval'; UNKNOWN='unresolved_with_sound_bound'; UNSUPPORTED='unsupported'; INCONSISTENT='inconsistent'
class UnitKind(str,Enum): WORD='word'; ATOM='atom'; BIN='bin'; DENSITY_INTERVAL='density_interval'; MISSING='missing'

@dataclass(frozen=True)
class Interval:
    lo:F;hi:F
    def __post_init__(self):
        require(type(self.lo) is F and type(self.hi) is F,'interval endpoints must be exact Fraction');require(self.lo<=self.hi,'inverted interval')
    def bounded(self,low:F,high:F):
        require(low<=self.lo<=self.hi<=high,'interval violates certified range');return self

@dataclass(frozen=True)
class InputValidity:
    raw_sha256:str;semantic_sha256:str;schema_valid:bool;domain_state:DomainState;capability:Capability
    proof_refs:tuple[str,...]=();reason:str=''
    def __post_init__(self):
        digest(self.raw_sha256);digest(self.semantic_sha256);require(type(self.schema_valid) is bool,'schema_valid must be bool');choice(self.domain_state,DomainState);choice(self.capability,Capability);hashes(self.proof_refs)
        if self.domain_state in (DomainState.PROVEN,DomainState.VIOLATION):require(bool(self.proof_refs),'domain assertion needs evidence')
        if not self.schema_valid:require(self.domain_state is DomainState.UNPROVEN,'invalid schema has no verified domain facts')

@dataclass(frozen=True)
class DomainProof:
    input_sha256:str;state:DomainState;methods:tuple[str,...];proof_refs:tuple[str,...];place_bounds:tuple[tuple[str,int],...]=();depth_bound:Optional[int]=None;reason:str=''
    def __post_init__(self):
        digest(self.input_sha256);choice(self.state,DomainState);tup(self.methods);[token(v) for v in self.methods];hashes(self.proof_refs);tup(self.place_bounds)
        names=[]
        for p,b in self.place_bounds: names.append(token(p));integer(b)
        require(len(set(names))==len(names),'duplicate place bound')
        if self.depth_bound is not None:integer(self.depth_bound)
        if self.state is DomainState.PROVEN:require(bool(self.place_bounds) and self.depth_bound is not None and bool(self.proof_refs),'domain proof needs finite bounds and certificate')
        if self.state is DomainState.VIOLATION:require(bool(self.proof_refs),'violation needs real witness')

@dataclass(frozen=True)
class Affine:
    offset:F;terms:tuple[tuple[str,F],...]=()
    def __post_init__(self):
        require(type(self.offset) is F,'affine offset exact Fraction');tup(self.terms);ids=[]
        for v,c in self.terms:ids.append(token(v));require(type(c) is F and c!=0,'nonzero exact coefficient required')
        require(ids==sorted(set(ids)),'affine variables sorted, unique')
    @property
    def variables(self):return frozenset(v for v,_ in self.terms)

@dataclass(frozen=True)
class Constraint:
    name:str;affine:Affine;relation:str # affine relation 0
    def __post_init__(self):token(self.name);choice(self.affine,Affine);require(self.relation in ('<=','<','=='),'unsupported relation')

@dataclass(frozen=True)
class Marking:
    counts:tuple[tuple[str,int],...]
    def __post_init__(self):
        tup(self.counts);ids=[]
        for p,n in self.counts:ids.append(token(p));integer(n,1)
        require(ids==sorted(set(ids)),'marking places sorted and unique, omit zero')

@dataclass(frozen=True)
class Sample:
    id:str;transition_id:str;enable_event_id:str;law_sha256:str;support_lo:F;support_hi:Optional[F]
    def __post_init__(self):
        token(self.id);token(self.transition_id);token(self.enable_event_id);digest(self.law_sha256);require(type(self.support_lo) is F and self.support_lo>=0,'invalid sample support')
        if self.support_hi is not None:require(type(self.support_hi) is F and self.support_hi>self.support_lo,'nondegenerate timed support required')

@dataclass(frozen=True)
class Clock:
    transition_id:str;sample_id:str;enable_time:Affine;deadline:Affine
    def __post_init__(self):
        token(self.transition_id);token(self.sample_id);choice(self.enable_time,Affine);choice(self.deadline,Affine)
        # Every clock has an absolute deadline = activation + its one original sample.
        wanted=dict(self.enable_time.terms);wanted[self.sample_id]=wanted.get(self.sample_id,F(0))+1
        wanted={k:v for k,v in wanted.items() if v}
        require(self.deadline.offset==self.enable_time.offset and dict(self.deadline.terms)==wanted,'deadline is not enable_time + original sample')

@dataclass(frozen=True)
class TraceStep:
    id:str;transition_id:str;before:Marking;mid:Marking;after:Marking;firing_time:Affine
    clocks_before:tuple[Clock,...];clocks_after:tuple[Clock,...];observed_label:Optional[str]
    def __post_init__(self):
        token(self.id);token(self.transition_id)
        for x in (self.before,self.mid,self.after):choice(x,Marking)
        before,mid,after=map(lambda m:dict(m.counts),(self.before,self.mid,self.after))
        require(all(n<=before.get(p,0) and n<=after.get(p,0) for p,n in mid.items()),'intermediate marking must be contained in before and after')
        choice(self.firing_time,Affine)
        for clocks in (self.clocks_before,self.clocks_after):
            tup(clocks);[choice(c,Clock) for c in clocks];require(len({c.transition_id for c in clocks})==len(clocks),'duplicate active clock')
        if self.observed_label is not None:token(self.observed_label)

@dataclass(frozen=True)
class PathRegion:
    id:str;parent_id:Optional[str];input_sha256:str;history:tuple[TraceStep,...];samples:tuple[Sample,...];active:tuple[Clock,...]
    weight:F;mass_constraints:tuple[Constraint,...];support_constraints:tuple[Constraint,...];termination:Optional[Termination]
    event_class:Class;first_fault:Optional[Affine];first_completion:Optional[Affine];frontier_reason:Optional[str];partition_ref:Optional[str]
    def __post_init__(self):
        token(self.id);digest(self.input_sha256)
        if self.parent_id is not None: token(self.parent_id);require(self.parent_id!=self.id,'self-parent')
        for seq,typ in ((self.history,TraceStep),(self.samples,Sample),(self.active,Clock),(self.mass_constraints,Constraint),(self.support_constraints,Constraint)):
            tup(seq);[choice(x,typ) for x in seq]
        require(type(self.weight) is F and 0<self.weight<=1,'weight must be exact positive probability');choice(self.event_class,Class)
        ids={s.id for s in self.samples};require(len(ids)==len(self.samples),'duplicate sample id');require(len({(s.transition_id,s.enable_event_id) for s in self.samples})==len(self.samples),'duplicate sample for same enabling event')
        require(len({s.id for s in self.history})==len(self.history),'duplicate step id')
        require(all(a.after==b.before for a,b in zip(self.history,self.history[1:])),'discontinuous marking history')
        clocks=list(self.active)
        for s in self.history:clocks.extend(s.clocks_before);clocks.extend(s.clocks_after)
        require(len({c.transition_id for c in self.active})==len(self.active),'duplicate current active clock')
        require(all(c.sample_id in ids for c in clocks),'clock refers to missing sample')
        byid={s.id:s for s in self.samples};require(all(byid[c.sample_id].transition_id==c.transition_id for c in clocks),'clock/sample transition mismatch')
        aff=[c.enable_time for c in clocks]+[c.deadline for c in clocks]+[s.firing_time for s in self.history]+[c.affine for c in self.mass_constraints+self.support_constraints]
        for a in (self.first_fault,self.first_completion):
            if a is not None:choice(a,Affine);aff.append(a)
        require(all(a.variables<=ids for a in aff),'expression refers to absent original sample')
        if self.termination is not None:choice(self.termination,Termination)
        if self.termination is Termination.FRONTIER:token(self.frontier_reason)
        else:require(self.frontier_reason is None,'frontier reason on non-frontier')
        if self.termination is Termination.COMPLETE:require(self.first_completion is not None,'completed region lacks first completion')
        if self.partition_ref is not None:digest(self.partition_ref)

@dataclass(frozen=True)
class RegionPartition:
    parent_id:str;children:tuple[str,...];input_sha256:str;proof_ref:str
    def __post_init__(self):
        token(self.parent_id);tup(self.children);[token(x) for x in self.children];require(bool(self.children) and len(set(self.children))==len(self.children) and self.parent_id not in self.children,'invalid child partition');digest(self.input_sha256);digest(self.proof_ref)
        # coverage/disjointness checked by future C2, not this structural type

@dataclass(frozen=True)
class SupportCertificate:
    input_sha256:str;vc:Tri;violations:tuple[str,...];exhaustion_ref:Optional[str];unresolved:tuple[str,...]
    def __post_init__(self):
        digest(self.input_sha256);choice(self.vc,Tri);hashes(self.violations);hashes(self.unresolved)
        if self.exhaustion_ref is not None:digest(self.exhaustion_ref)
        if self.vc is Tri.YES:require(self.exhaustion_ref is not None and not self.unresolved and not self.violations,'vc=1 needs exhaustion and no unresolved/support violation')
        elif self.vc is Tri.NO:require(bool(self.violations),'vc=0 needs violation witness')
        else:require(not self.violations,'unknown vc cannot ignore established violation')

@dataclass(frozen=True)
class CertifiedMeasure:
    input_sha256:str;region_id:str;query_key:str;kind:MeasureKind;state:MeasureState;bounds:Optional[Interval];proof_ref:Optional[str];method:str
    def __post_init__(self):
        digest(self.input_sha256);token(self.region_id);token(self.query_key);choice(self.kind,MeasureKind);choice(self.state,MeasureState);token(self.method)
        if self.state in (MeasureState.UNSUPPORTED,MeasureState.INCONSISTENT):require(self.bounds is None and self.proof_ref is None,'failure cannot carry a claimed bound');return
        choice(self.bounds,Interval);digest(self.proof_ref);require(self.bounds.lo>=0,'nonnegative measure');
        if self.kind is MeasureKind.MASS:self.bounds.bounded(F(0),F(1))
        if self.state is MeasureState.EXACT:require(self.bounds.lo==self.bounds.hi,'exact measure has nonzero interval width')

@dataclass(frozen=True)
class ObservationUnit:
    kind:UnitKind;word:Optional[tuple[str,...]]=None;value:Optional[F]=None;lo:Optional[F]=None;hi:Optional[F]=None;mark:Optional[str]=None
    def __post_init__(self):
        choice(self.kind,UnitKind)
        if self.word is not None:tup(self.word);[token(x) for x in self.word]
        for x in (self.value,self.lo,self.hi):
            if x is not None:require(type(x) is F and (self.kind is UnitKind.BIN or x>=0),'exact rational observation coordinate required; physical duration nonnegative')
        if self.kind is UnitKind.ATOM:require(self.value is not None and self.lo is None and self.hi is None,'atomic value expected')
        elif self.kind in (UnitKind.BIN,UnitKind.DENSITY_INTERVAL):require(self.value is None and self.lo is not None and self.hi is not None and self.lo<self.hi,'nonempty interval expected')
        else:require(self.value is None and self.lo is None and self.hi is None,'non-time unit has time fields')
        if self.kind is UnitKind.WORD:require(self.word is not None,'word unit needs word, including empty tuple')
        if self.mark is not None:token(self.mark)

@dataclass(frozen=True)
class ObservationMeasure:
    unit:ObservationUnit;class_id:Class;mass:CertifiedMeasure;density:Optional[CertifiedMeasure]=None;source_region_ids:tuple[str,...]=()
    def __post_init__(self):
        choice(self.unit,ObservationUnit);choice(self.class_id,Class);require(self.class_id is not Class.UNKNOWN,'resolved cell must have class');choice(self.mass,CertifiedMeasure);require(self.mass.kind is MeasureKind.MASS,'cell total must be mass');tup(self.source_region_ids);[token(x) for x in self.source_region_ids];require(bool(self.source_region_ids) and len(set(self.source_region_ids))==len(self.source_region_ids),'cell needs distinct region references')
        if self.density is not None:choice(self.density,CertifiedMeasure);require(self.unit.kind is UnitKind.DENSITY_INTERVAL and self.density.kind is MeasureKind.DENSITY,'continuous density only in density interval');require(self.density.input_sha256==self.mass.input_sha256,'source input inconsistency')

@dataclass(frozen=True)
class JointMeasureEnvelope:
    input_sha256:str;joint_key:str;q0:Interval;q1:Interval;cells:tuple[ObservationMeasure,...];frontier_mass:Interval;frontier_refs:tuple[str,...];complete:bool;proof_ref:str
    def __post_init__(self):
        digest(self.input_sha256);digest(self.joint_key);digest(self.proof_ref)
        for b in (self.q0,self.q1,self.frontier_mass):choice(b,Interval);b.bounded(F(0),F(1))
        require(self.q0.lo+self.q1.lo<=1<=self.q0.hi+self.q1.hi,'class intervals violate complement')
        hashes(self.frontier_refs);require(type(self.complete) is bool,'complete must be bool');tup(self.cells);[choice(c,ObservationMeasure) for c in self.cells]
        if self.frontier_mass.hi>0:require(bool(self.frontier_refs),'unresolved mass requires frontier source')
        if self.complete:require(self.frontier_mass.hi==0 and not self.frontier_refs,'complete has frontier')
        seen=set();units={};sums={Class.H0:[F(0),F(0)],Class.H1:[F(0),F(0)]}
        for c in self.cells:
            require(c.mass.input_sha256==self.input_sha256,'cell input identity mismatch');key=(c.unit,c.class_id);require(key not in seen,'duplicate joint observation cell and class');seen.add(key)
            require(c.mass.bounds is not None,'unbounded cell is not an envelope');b=c.mass.bounds;sums[c.class_id][0]+=b.lo;sums[c.class_id][1]+=b.hi
            if c.unit.kind in (UnitKind.BIN,UnitKind.DENSITY_INTERVAL):units.setdefault((c.unit.word,c.unit.mark),set()).add((c.unit.kind,c.unit.lo,c.unit.hi))
        for vals in units.values():
            seq=sorted(vals,key=lambda x:(x[1],x[2],x[0].value));require(len({v[0] for v in seq})<=1,'bin and density interval mixed within same observation component');require(all(a[2]<=b[1] for a,b in zip(seq,seq[1:])),'overlapping observation interval cells')
        feasible=[]
        for k,q in ((Class.H0,self.q0),(Class.H1,self.q1)):
            lo,hi=sums[k]
            # The same unknown mass may contribute to either hypothesis, but
            # only the aggregate once. This is a necessary feasibility guard,
            # not a substitute for the later disjoint partition proof.
            low=max(q.lo,lo);high=min(q.hi,hi+self.frontier_mass.hi)
            require(low<=high,'class and observation mass intervals inconsistent')
            feasible.append((low,high))
        require(sum(q[0] for q in feasible)<=1<=sum(q[1] for q in feasible),'joint class intersections violate complement')
        require(sums[Class.H0][0]+sums[Class.H1][0]+self.frontier_mass.lo<=1<=sums[Class.H0][1]+sums[Class.H1][1]+self.frontier_mass.hi,'resolved and unknown mass cannot contain root mass 1')
        # full measure/observation equality verified in future C3-C5, NOT by these structural checks

@dataclass(frozen=True)
class RiskBoundCertificate:
    input_sha256:str;envelope_sha256:str;prior0:F;prior1:F;delta:F;pe:Interval;gamma:Interval;reliable:tuple[str,...];unreliable:tuple[str,...];unknown:tuple[str,...];proof_ref:str
    def __post_init__(self):
        digest(self.input_sha256);digest(self.envelope_sha256);digest(self.proof_ref)
        require(type(self.prior0) is F and type(self.prior1) is F and self.prior0>0 and self.prior1>0 and self.prior0+self.prior1==1,'invalid exact decision priors');require(type(self.delta) is F and 0<self.delta<F(1,2),'delta must be in (0,1/2)')
        choice(self.pe,Interval);choice(self.gamma,Interval);self.pe.bounded(F(0),min(self.prior0,self.prior1));self.gamma.bounded(F(0),F(1));refs=[]
        for v in (self.reliable,self.unreliable,self.unknown):hashes(v);refs.extend(v)
        require(len(set(refs))==len(refs),'risk cells belong to distinct classes')

@dataclass(frozen=True)
class ProofNode:
    input_sha256:str;stage:Stage;rule_id:str;parents:tuple[str,...];payload_sha256:str
    def __post_init__(self):digest(self.input_sha256);choice(self.stage,Stage);token(self.rule_id);hashes(self.parents);digest(self.payload_sha256)
    @property
    def id(self):return evidence_sha(self)

@dataclass(frozen=True)
class ProofGraph:
    input_sha256:str;nodes:tuple[ProofNode,...]
    def __post_init__(self):
        digest(self.input_sha256);tup(self.nodes);known={};ancestry={}
        # Require every dependency to precede its child: acyclic canonical graph.
        for n in self.nodes:
            choice(n,ProofNode);require(n.input_sha256==self.input_sha256,'proof input mismatch');require(n.id not in known,'duplicate proof node');require(all(x in known for x in n.parents),'unresolved or cyclic proof dependency')
            ancestors=set().union(*(ancestry[x]|{known[x].stage} for x in n.parents)) if n.parents else set()
            if n.stage is Stage.INPUT:require(not n.parents,'input node cannot depend on claims')
            else:require(Stage.INPUT in ancestors,'non-input evidence requires input ancestry')
            required={Stage.PARTITION:Stage.FIRING,Stage.MASS:Stage.PARTITION,Stage.PROJECTION:Stage.MASS,Stage.RISK:Stage.PROJECTION}.get(n.stage)
            if required:require(required in ancestors,'proof stage missing prerequisite')
            if n.stage is Stage.DECISION:require(Stage.MASS in ancestors and Stage.FIRING in ancestors,'decision needs applicability and support ancestry')
            known[n.id]=n;ancestry[n.id]=ancestors
        require(sum(n.stage is Stage.INPUT for n in self.nodes)==1,'need one input root')
    @property
    def structural_status(self):return 'STRUCTURE_VALID_ONLY_NOT_VERIFIED'

@dataclass(frozen=True)
class ExecutionReceiptSchema:
    request_sha256:str;source_sha256:str;environment_sha256:str;attempt_id:str;status:ExecutionStatus
    # Schema only. Existence of this object is NOT evidence that a process ran.
    result_sha256:Optional[str];stdout_sha256:str;stderr_sha256:str;cpu_seconds:F;wall_seconds:F;rss_kib:int;exit_code:int
    def __post_init__(self):
        for x in (self.request_sha256,self.source_sha256,self.environment_sha256,self.stdout_sha256,self.stderr_sha256):digest(x)
        if self.result_sha256 is not None:digest(self.result_sha256)
        if self.status is ExecutionStatus.CERTIFIED:require(self.result_sha256 is not None and self.exit_code==0,'successful receipt requires output and exit 0')
        token(self.attempt_id);choice(self.status,ExecutionStatus);require(type(self.cpu_seconds) is F and self.cpu_seconds>=0 and type(self.wall_seconds) is F and self.wall_seconds>=0,'invalid resource measurement');integer(self.rss_kib);require(type(self.exit_code) is int,'exit code must be integer')

@dataclass(frozen=True)
class AlignmentSidecar:
    left_model_sha256:str;right_model_sha256:str;relation:str;evidence_refs:tuple[str,...]
    def __post_init__(self):digest(self.left_model_sha256);digest(self.right_model_sha256);token(self.relation);hashes(self.evidence_refs)

# Universal, wire-independent target contract. The legacy adapter is a restricted
# source codec; new observation modes belong here, never in a separate solver.
class DistributionKind(str,Enum): UNIFORM='uniform'; POLYNOMIAL='piecewise_polynomial'; EXPONENTIAL='exponential'
class TransitionKind(str,Enum): IMMEDIATE='immediate'; TIMED='timed'
class ObsDimension(str,Enum): WORD='word'; TIME='time'
class TimePrecision(str,Enum): NO_TIME='not_applicable'; EXACT='continuous'; QUANTIZED='half_open_quantized'

@dataclass(frozen=True)
class DensityPiece:
    support:Interval;coefficients:tuple[F,...]
    def __post_init__(self):
        choice(self.support,Interval);require(0<=self.support.lo<self.support.hi,'density piece requires positive-width nonnegative domain');tup(self.coefficients);require(bool(self.coefficients) and all(type(v) is F for v in self.coefficients),'exact polynomial coefficients required');require(any(v!=0 for v in self.coefficients),'identically zero piece cannot describe exact support')
    def mass(self):return sum(c*(self.support.hi**(i+1)-self.support.lo**(i+1))/(i+1) for i,c in enumerate(self.coefficients))

@dataclass(frozen=True)
class DistributionLaw:
    kind:DistributionKind;lo:F;hi:Optional[F];pieces:tuple[DensityPiece,...]=();rate:Optional[F]=None
    def __post_init__(self):
        choice(self.kind,DistributionKind);require(type(self.lo) is F and self.lo>=0,'distribution lower support invalid');tup(self.pieces);[choice(p,DensityPiece) for p in self.pieces]
        if self.kind is DistributionKind.EXPONENTIAL:
            require(self.lo==0 and self.hi is None and type(self.rate) is F and self.rate>0 and not self.pieces,'exponential requires true infinite upper support and positive rate');return
        require(type(self.hi) is F and self.hi>self.lo and self.rate is None,'finite timed distribution requires nondegenerate finite support')
        if self.kind is DistributionKind.UNIFORM:require(not self.pieces,'uniform cannot have polynomial pieces')
        else:
            require(bool(self.pieces) and self.pieces[0].support.lo==self.lo and self.pieces[-1].support.hi==self.hi,'pieces must match law support');require(all(a.support.hi==b.support.lo for a,b in zip(self.pieces,self.pieces[1:])),'pieces must partition support');require(sum(p.mass() for p in self.pieces)==1,'law must integrate to one')
            # Nonnegativity is a separate distribution proof (not merely integral one).

@dataclass(frozen=True)
class CoreTransition:
    id:str;kind:TransitionKind;pre:Marking;post:Marking;label:Optional[str];weight:Optional[F];law:Optional[DistributionLaw];role:Optional[str]=None
    def __post_init__(self):
        token(self.id);choice(self.kind,TransitionKind);choice(self.pre,Marking);choice(self.post,Marking)
        if self.label is not None:token(self.label)
        if self.role is not None:require(type(self.role) is str,'role metadata must be string')
        if self.kind is TransitionKind.IMMEDIATE:require(self.law is None and type(self.weight) is F and self.weight>0,'invalid immediate law/weight')
        else:choice(self.law,DistributionLaw);require(self.weight is None,'timed transition has immediate weight')

@dataclass(frozen=True)
class CoreModel:
    places:tuple[str,...];initial:Marking;transitions:tuple[CoreTransition,...]
    def __post_init__(self):
        tup(self.places);[token(p) for p in self.places];require(bool(self.places) and list(self.places)==sorted(set(self.places)),'canonical places sorted unique');choice(self.initial,Marking);tup(self.transitions);[choice(t,CoreTransition) for t in self.transitions]
        tids=[t.id for t in self.transitions];require(tids==sorted(set(tids)),'canonical transition IDs sorted unique')
        places=set(self.places);require({p for p,_ in self.initial.counts}<=places,'initial marking references missing place')
        for t in self.transitions:require({p for p,_ in t.pre.counts+t.post.counts}<=places,'arc references missing place')

@dataclass(frozen=True)
class TaskContract:
    H_psi:F;B_c:F;B_d:F;horizon:F;k_bound:int;fault_transitions:tuple[str,...];completion_transitions:tuple[str,...];completion_markings:tuple[Marking,...];termination_policy_id:Optional[str]
    def __post_init__(self):
        require(all(type(x) is F for x in (self.H_psi,self.B_c,self.B_d,self.horizon)),'time bounds must be exact')
        require(self.H_psi>=0 and self.B_c>0 and self.B_d>=0 and self.horizon==self.H_psi+self.B_c+self.B_d,'physical horizon inconsistency');integer(self.k_bound,1)
        for x in (self.fault_transitions,self.completion_transitions):tup(x);[token(t) for t in x];require(list(x)==sorted(set(x)),'canonical transition set sorted unique')
        tup(self.completion_markings);[choice(x,Marking) for x in self.completion_markings];require(bool(self.completion_markings) and len(set(self.completion_markings))==len(self.completion_markings),'nonempty unique completion marking set')
        if self.termination_policy_id is not None:token(self.termination_policy_id)

@dataclass(frozen=True)
class ObservationContract:
    dimensions:tuple[ObsDimension,...];precision:TimePrecision;origin:Optional[F];width:Optional[F];external_termination_policy_id:Optional[str];map_id:str
    def __post_init__(self):
        tup(self.dimensions);[choice(x,ObsDimension) for x in self.dimensions];require(bool(self.dimensions) and len(set(self.dimensions))==len(self.dimensions),'observation dimensions nonempty unique');choice(self.precision,TimePrecision);token(self.map_id)
        if self.external_termination_policy_id is not None:token(self.external_termination_policy_id)
        if ObsDimension.TIME not in self.dimensions:require(self.precision is TimePrecision.NO_TIME,'word-only observation cannot use time precision')
        else:require(self.precision in (TimePrecision.EXACT,TimePrecision.QUANTIZED),'time observation needs precision')
        if self.precision is TimePrecision.QUANTIZED:require(type(self.origin) is F and type(self.width) is F and self.width>0,'quantizer needs explicit exact origin and positive width')
        else:require(self.origin is None and self.width is None,'nonquantized observation cannot have quantizer parameters')

@dataclass(frozen=True)
class DecisionParameters:
    pi0:F;pi1:F;epsilon:F;delta:F;gamma:F
    def __post_init__(self):
        require(all(type(v) is F for v in (self.pi0,self.pi1,self.epsilon,self.delta,self.gamma)),'exact decision parameters required');require(self.pi0>0 and self.pi1>0 and self.pi0+self.pi1==1,'invalid priors');require(0<=self.epsilon<=1 and 0<self.delta<F(1,2) and 0<=self.gamma<=1,'invalid diagnosis threshold')

@dataclass(frozen=True)
class BudgetContract:
    max_nodes:int;max_depth:int;max_splits:int;cpu_seconds:Optional[F];wall_seconds:Optional[F]
    def __post_init__(self):
        integer(self.max_nodes,1);integer(self.max_depth,1);integer(self.max_splits)
        for v in (self.cpu_seconds,self.wall_seconds):
            if v is not None:require(type(v) is F and v>0,'explicit duration budget must be positive exact rational')

@dataclass(frozen=True)
class CanonicalContract:
    source_raw_sha:str;legacy_semantic_sha:str;model:CoreModel;task:TaskContract;observation:ObservationContract;decision:DecisionParameters;budget:BudgetContract
    def __post_init__(self):
        digest(self.source_raw_sha);digest(self.legacy_semantic_sha)
        for v,t in ((self.model,CoreModel),(self.task,TaskContract),(self.observation,ObservationContract),(self.decision,DecisionParameters),(self.budget,BudgetContract)):choice(v,t)
        tr={t.id:t for t in self.model.transitions};require(set(self.task.fault_transitions+self.task.completion_transitions)<=set(tr),'task references missing transition');require(all(tr[t].label is None for t in self.task.fault_transitions),'observable fault prohibited');require(self.model.initial not in self.task.completion_markings,'initial completion prohibited')
        for m in self.task.completion_markings:require({p for p,_ in m.counts}<=set(self.model.places),'completion marking references missing place')
    @property
    def joint_key(self):return evidence_sha((SCHEMA_VERSION,self.model,self.task,self.observation))
    @property
    def semantic_sha(self):return evidence_sha((SCHEMA_VERSION,self.model,self.task,self.observation,self.decision,self.budget))
    @property
    def pending_semantic_obligations(self):
        return tuple(x for x,pending in [('LEGAL_TERMINATION_POLICY_UNSPECIFIED',self.task.termination_policy_id is None),('EXTERNAL_TERMINATION_OBSERVATION_UNSPECIFIED',self.observation.external_termination_policy_id is None)] if pending)

def bridge_legacy(a):
    """Convert strictly validated legacy envelope into universal typed contract.
    Unknown legacy observation/termination metadata remains explicitly unknown.
    Does not certify the law, support, or executable capability.
    """
    from canonical_adapter import CanonicalInput,parse_canonical
    require(type(a) is CanonicalInput,'real canonical adapter object required')
    a=parse_canonical(a.to_bytes()) # replay original bytes before trusting normalized data
    n=a.normalized;m=n['model'];t=n['task'];o=n['observation'];d=n['decision'];b=n['budget']
    mark=lambda x:Marking(tuple(sorted(x.items())))
    def law(x):
        if x is None:return None
        k=DistributionKind(x['kind']);lo,hi=x['support'];pcs=tuple(DensityPiece(Interval(*map(rat,p['interval'])),tuple(map(rat,p['coeffs']))) for p in x.get('pieces',[]));return DistributionLaw(k,rat(lo),None if hi is None else rat(hi),pcs,rat(x['rate']) if 'rate' in x else None)
    cm=CoreModel(tuple(m['places']),mark(m['initial']),tuple(CoreTransition(x['id'],TransitionKind(x['kind']),mark(x['pre']),mark(x['post']),x['label'],None if x['weight'] is None else rat(x['weight']),law(x['distribution']),x.get('role')) for x in m['transitions']))
    task=TaskContract(*(rat(t[k]) for k in ('H_psi','B_c','B_d','horizon')),t['k_bound'],tuple(t['fault_transitions']),tuple(t['completion_transitions']),tuple(mark(x) for x in t['completion_markings']),t['termination_policy'])
    precision=TimePrecision.EXACT if o['precision']=='Q1' else TimePrecision.QUANTIZED
    obs=ObservationContract(tuple(ObsDimension(x) for x in o['dimensions']),precision,None if o['quant_origin'] is None else rat(o['quant_origin']),None if o['quant_width'] is None else rat(o['quant_width']),o['termination_observable'],o['kind'])
    dec=DecisionParameters(*(rat(d[z]) for z in ('pi0','pi1','epsilon','delta','gamma')))
    bud=BudgetContract(b['max_nodes'],b['max_depth'],b['max_splits'],None if b.get('cpu_seconds') is None else rat(b['cpu_seconds']),None if b.get('wall_seconds') is None else rat(b['wall_seconds']))
    return CanonicalContract(a.raw_sha256,a.semantic_sha256,cm,task,obs,dec,bud)
