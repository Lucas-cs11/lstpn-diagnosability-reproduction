"""symbolic path and support canonical symbolic timed firing and path event construction.

No integration/risk/probability decision. A supplied policy is a declared
scenario, not an assertion that unspecified legacy policy is resolved.
All mathematical objects use fixed canonical mathematical contract immutable types.
"""
from dataclasses import dataclass, replace
from fractions import Fraction as F
from itertools import combinations
from time import monotonic, process_time
from core.contracts import (CanonicalContract, Marking, Affine, Constraint, Clock, Sample,
  TraceStep, PathRegion, Termination, Class, TransitionKind, RegionPartition,
  evidence_sha, digest, require, token, integer, choice)

def const(x): return Affine(F(x))
def variable(s): return Affine(F(0),((s,F(1)),))
def plus(a,b):
    v=dict(a.terms)
    for k,c in b.terms:v[k]=v.get(k,F(0))+c
    return Affine(a.offset+b.offset,tuple(sorted((k,c) for k,c in v.items() if c)))
def neg(a):return Affine(-a.offset,tuple((k,-c) for k,c in a.terms))
def minus(a,b):return plus(a,neg(b))
def compare(a,op,b,label):return Constraint(label,minus(a,b),op)
def le(a,b,label):return compare(a,'<=',b,label)
def lt(a,b,label):return compare(a,'<',b,label)
def eq(a,b,label):return compare(a,'==',b,label)
def val(a,w):return a.offset+sum(c*w[k] for k,c in a.terms)
def marking(d):return Marking(tuple(sorted((p,n) for p,n in d.items() if n)))
def enabled(model,m):
    v=dict(m.counts)
    return tuple(t for t in model.transitions if all(v.get(p,0)>=n for p,n in t.pre.counts))
def update(m,t):
    v=dict(m.counts)
    require(all(v.get(p,0)>=n for p,n in t.pre.counts),'transition not enabled')
    for p,n in t.pre.counts:v[p]-=n
    mid=marking(v)
    for p,n in t.post.counts:v[p]=v.get(p,0)+n
    return mid,marking(v)

@dataclass(frozen=True)
class ReplayPolicy:
    """Explicit scenario, with original-source evidence references kept apart.

    A nonempty source ref does not by itself prove correctness. Formal canonical mathematical contract
    entry remains disabled. None is not interpreted as false or empty.
    """
    legal_stop_markings: tuple
    completion_time_available: bool
    termination_observable: bool
    include_record_end_zero: bool
    provenance_refs: tuple
    scope: str # DERIVED_SCENARIO or SOURCE_EVIDENCE_PENDING_CHECK
    def __post_init__(self):
        require(type(self.legal_stop_markings) is tuple,'explicit stop marking tuple required')
        require(all(type(m) is Marking for m in self.legal_stop_markings),'invalid stop marking')
        require(len(set(self.legal_stop_markings))==len(self.legal_stop_markings),'duplicate stop marking')
        require(all(type(x) is bool for x in (self.completion_time_available,self.termination_observable,self.include_record_end_zero)),'explicit observation/endpoint policy required')
        require(self.scope in ('DERIVED_SCENARIO','SOURCE_EVIDENCE_PENDING_CHECK'),'explicit policy scope required')
        require(type(self.provenance_refs) is tuple and bool(self.provenance_refs),'missing policy source')
        for s in self.provenance_refs:digest(s)

@dataclass(frozen=True)
class Node:
    region:PathRegion
    marking:Marking
    now:Affine
    cutoff:Affine
    phase:str # OPEN, CHOOSE_CUTOFF, TERMINAL, TIE_ZERO, FRONTIER
    mode:str  # SUPPORT or MASS
    record_complete:bool
    end_time:Affine|None=None
    zero_face_ref:str|None=None
    resume_phase:str|None=None
    proposed_end_time:Affine|None=None

@dataclass(frozen=True)
class Branch:
    key:str
    action:str # FIRE, END, CUTOFF, TIE_ZERO
    guard:tuple
    discrete_key:str
    tid:str|None=None
    time:Affine|None=None
    event_class:Class|None=None
    factor:F=F(1)
    termination:Termination|None=None
    cutoff:Affine|None=None
    record_complete:bool=False
    zero_eq:Constraint|None=None

@dataclass(frozen=True)
class EdgeRecord:
    branch:Branch
    outcome:str  # FEASIBLE, INFEASIBLE, UNKNOWN
    feasibility:object
    child_id:str|None

@dataclass(frozen=True)
class Expansion:
    node_id:str
    edges:tuple
    partition:RegionPartition|None
    discrete:bool

@dataclass(frozen=True)
class Tree:
    contract:CanonicalContract
    policy:ReplayPolicy
    run_key:str
    mode:str
    root_id:str
    nodes:tuple
    expansions:tuple
    root_feasible:object
    used_splits:int
    node_limit:int
    depth_limit:int
    split_limit:int
    feasibility_rows:int
    status:str
    # no verdict and no probability mass
    @property
    def byid(self):return {x.region.id:x for x in self.nodes}
    @property
    def leaves(self):return tuple(n for n in self.nodes if n.phase in ('TERMINAL','TIE_ZERO','FRONTIER'))

def run_identity(contract,policy,mode):
    choice(contract,CanonicalContract);choice(policy,ReplayPolicy)
    require(mode in ('SUPPORT','MASS'),'mode')
    require(all({p for p,_ in m.counts}<=set(contract.model.places) for m in policy.legal_stop_markings),'legal stop references unknown place')
    return evidence_sha(('r1-symbolic/v1',contract.joint_key,policy,mode))

def _alloc(t,stepid,now):
    law=t.law;sid='sample:'+stepid+':'+t.id
    s=Sample(sid,t.id,stepid,evidence_sha(law),law.lo,law.hi)
    clock=Clock(t.id,sid,now,plus(now,variable(sid)))
    guard=(le(const(law.lo),variable(sid),'support-lo:'+sid),)
    if law.hi is not None:guard+=(le(variable(sid),const(law.hi),'support-hi:'+sid),)
    return s,clock,guard

def root(contract,policy,mode):
    k=run_identity(contract,policy,mode);require(all(v<=contract.task.k_bound for _,v in contract.model.initial.counts),'initial marking violates k bound');now=const(0);samples=[];cl=[];guard=[]
    for t in enabled(contract.model,contract.model.initial):
        if t.kind is TransitionKind.TIMED:
            s,c,g=_alloc(t,'initial',now);samples.append(s);cl.append(c);guard.extend(g)
    g=tuple(guard)
    r=PathRegion(evidence_sha((k,'root')),None,contract.semantic_sha,(),tuple(samples),tuple(cl),F(1),g,g,None,Class.UNKNOWN,None,None,None,None)
    return Node(r,contract.model.initial,now,const(contract.task.horizon),'OPEN',mode,False)

def finish_branch(n,key,g,term,endtime,record_complete=False):
    return Branch(key,'END',g,'continuous',time=endtime,termination=term,record_complete=record_complete)

def branch_specs(contract,policy,n):
    """Complete local successor alternatives before exact feasibility filtering.
    SUPPORT nonstrict winner regions may overlap on genuine ties; MASS strict
    winners+explicit equality strata partition the sample event. Immediate
    choices form separate discrete alternatives with exact weights.
    """
    require(n.phase in ('OPEN','CHOOSE_CUTOFF','CHECK_RECORD_END'),'terminal has no successors')
    r=n.region;t=contract.task
    if n.phase=='CHECK_RECORD_END':
        return (finish_branch(n,'record-end-now',(eq(n.now,n.cutoff,'record-end-now'),),Termination.COMPLETE,n.cutoff,n.record_complete),
                Branch('record-continue','CONTINUE',(lt(n.now,n.cutoff,'record-before-end'),),'continuous'))
    if n.phase=='CHOOSE_CUTOFF':
        desired=plus(r.first_completion,const(t.B_d));ha=const(t.horizon)
        return (Branch('cutoff-full','CUTOFF',(le(desired,ha,'bd-full'),),'continuous',cutoff=desired,record_complete=True),
                Branch('cutoff-truncated','CUTOFF',(lt(ha,desired,'bd-truncated'),),'continuous',cutoff=ha,record_complete=False))
    if r.first_completion is not None and t.B_d==0:
        return (finish_branch(n,'first-completion',(),Termination.COMPLETE,n.now,True),)
    if n.marking in policy.legal_stop_markings and r.first_completion is None:
        return (finish_branch(n,'legal-stop',(),Termination.LEGAL_STOP,n.now),)
    en=enabled(contract.model,n.marking)
    if not en:
        if r.first_completion is not None:return (finish_branch(n,'completed-no-more-events',(),Termination.COMPLETE,n.cutoff,n.record_complete),)
        return (finish_branch(n,'deadlock',(),Termination.DEADLOCK,n.now),)
    imm=tuple(t for t in en if t.kind is TransitionKind.IMMEDIATE)
    out=[]
    endpoint_cut=r.first_completion is not None and not policy.include_record_end_zero
    # The separate CHECK_RECORD_END node has already proved now < cutoff
    # before any discrete choice is allowed. The first completion step is included.
    prefix=()
    def firebranches(tr,when,g,factor,group):
        f=tr.id in t.fault_transitions and r.first_fault is None and r.first_completion is None
        if f:
            return (Branch('fire:'+evidence_sha((tr.id,'H1')),'FIRE',g+(le(when,const(t.H_psi),'fault-window-closed'),),group,tr.id,when,Class.H1,factor),
                    Branch('fire:'+evidence_sha((tr.id,'H0')),'FIRE',g+(lt(const(t.H_psi),when,'fault-after-window'),),group,tr.id,when,Class.H0,factor))
        return (Branch('fire:'+evidence_sha((tr.id,None)),'FIRE',g,group,tr.id,when,None,factor),)
    if imm:
        total=sum((x.weight for x in imm),F(0))
        for tr in imm:out.extend(firebranches(tr,n.now,prefix,tr.weight/total,'immediate:'+tr.id))
        return tuple(out)
    clock={c.transition_id:c for c in r.active}
    require(set(clock)=={x.id for x in en},'active clock/enabling mismatch')
    # A cut-off precedes every deadline; strict if the endpoint is included.
    horizon_guards=tuple((le(n.cutoff,c.deadline,'no-fire:'+i) if endpoint_cut else lt(n.cutoff,c.deadline,'no-fire:'+i)) for i,c in sorted(clock.items()))
    term=Termination.COMPLETE if r.first_completion is not None else Termination.HORIZON
    out.append(finish_branch(n,'horizon-before-next',prefix+horizon_guards,term,n.cutoff,n.record_complete if term is Termination.COMPLETE else False))
    for tr in en:
        when=clock[tr.id].deadline
        g=prefix+(le(n.now,when,'nonnegative-delay'),(lt(when,n.cutoff,'before-record-end') if endpoint_cut else le(when,n.cutoff,'within-horizon')))
        for i,c in sorted(clock.items()):
            if i==tr.id:continue
            g+=(le(when,c.deadline,'support-winner:'+i) if n.mode=='SUPPORT' else lt(when,c.deadline,'unique-winner:'+i),)
        out.extend(firebranches(tr,when,g,F(1),'continuous'))
    if n.mode=='MASS':
        ids=sorted(clock)
        # disjoint exact strata: the set of all jointly minimal timers.
        for size in range(2,len(ids)+1):
            for tied in combinations(ids,size):
                when=clock[tied[0]].deadline
                g=prefix+(le(n.now,when,'tie-delay'),(lt(when,n.cutoff,'tie-before-end') if endpoint_cut else le(when,n.cutoff,'tie-within-horizon')))
                equalities=tuple(eq(clock[i].deadline,when,'tie-equal:'+i) for i in tied[1:])
                g+=equalities+tuple(lt(when,clock[i].deadline,'tie-other:'+i) for i in ids if i not in tied)
                # Nontrivial equality in original independent continuous raw
                # variables is a zero Lebesgue-measure hyperplane. A constant
                # equality needs distinct proof and may not be discarded.
                zero=next((e for e in equalities if e.affine.terms),None)
                out.append(Branch('tie:'+evidence_sha(tied),'TIE_ZERO',g,'continuous',time=when,zero_eq=zero))
    return tuple(out)

def materialize(contract,policy,k,n,b):
    """Pure symbolic application of one branch; no feasibility assumptions."""
    r=n.region;ident=evidence_sha((k,r.id,b.key))
    guards=tuple(b.guard)
    # Each tree stores its own exact closed/strict support set; mass and support
    # are separate trees, never conflate a strict probability event with closed support.
    base=r.support_constraints+guards
    cls=r.event_class if b.event_class is None else b.event_class
    nr=replace(r,id=ident,parent_id=r.id,support_constraints=base,mass_constraints=base,partition_ref=None,event_class=cls)
    if b.action=='END':
        if cls is Class.UNKNOWN:cls=Class.H0
        return Node(replace(nr,termination=b.termination,event_class=cls),n.marking,n.now,n.cutoff,'TERMINAL',n.mode,b.record_complete,b.time)
    if b.action=='CUTOFF':return Node(nr,n.marking,n.now,b.cutoff,'OPEN' if policy.include_record_end_zero else 'CHECK_RECORD_END',n.mode,b.record_complete)
    if b.action=='CONTINUE':return Node(nr,n.marking,n.now,n.cutoff,'OPEN',n.mode,n.record_complete)
    if b.action=='TIE_ZERO':
        if b.zero_eq is None:return frontier(Node(nr,n.marking,n.now,n.cutoff,'OPEN',n.mode,n.record_complete), 'TIE_ZERO_UNPROVEN')
        return Node(nr,n.marking,n.now,n.cutoff,'TIE_ZERO',n.mode,n.record_complete,b.time,evidence_sha(b.zero_eq))
    require(b.action=='FIRE','unknown action')
    tr=next(x for x in contract.model.transitions if x.id==b.tid)
    mid,post=update(n.marking,tr);require(all(v<=contract.task.k_bound for _,v in post.counts),'actual marking violates k bound');before=enabled(contract.model,n.marking);middle=enabled(contract.model,mid);after=enabled(contract.model,post)
    present={x.id for x in before}&{x.id for x in middle}&{x.id for x in after}-{tr.id}
    old={c.transition_id:c for c in r.active};new=[];samples=[];extra=[]
    stepid='step:'+str(len(r.history)+1)+':'+tr.id
    for x in after:
        if x.kind is not TransitionKind.TIMED:continue
        if x.id in present:
            require(x.id in old,'missing persistent clock')
            new.append(old[x.id])
        else:
            s,c,g=_alloc(x,stepid,b.time);samples.append(s);new.append(c);extra.extend(g)
    fault=r.first_fault
    completion=r.first_completion
    if tr.id in contract.task.fault_transitions and fault is None and completion is None:fault=b.time
    phase='CHECK_RECORD_END' if completion is not None and not policy.include_record_end_zero else 'OPEN';complete=n.record_complete
    if completion is None:
        enter=post in contract.task.completion_markings;trigger=tr.id in contract.task.completion_transitions
        require(enter==trigger,'task completion marking/transition inconsistency')
        if enter:
            completion=b.time
            if cls is Class.UNKNOWN:cls=Class.H0
            if contract.task.B_d>0:phase='CHOOSE_CUTOFF'
    step=TraceStep(stepid,tr.id,n.marking,mid,post,b.time,r.active,tuple(new),tr.label)
    base+=tuple(extra)
    nr=replace(nr,history=r.history+(step,),samples=r.samples+tuple(samples),active=tuple(new),weight=r.weight*b.factor,
               support_constraints=base,mass_constraints=base,first_fault=fault,first_completion=completion,event_class=cls)
    return Node(nr,post,b.time,n.cutoff,phase,n.mode,complete)

def frontier(n,reason):
    return replace(n,phase='FRONTIER',region=replace(n.region,termination=Termination.FRONTIER,frontier_reason=reason),resume_phase=n.resume_phase or n.phase,proposed_end_time=n.proposed_end_time if n.resume_phase is not None else n.end_time,end_time=None)

def explore(contract,policy,mode='SUPPORT',*,max_nodes=None,max_depth=None,max_splits=None,feasibility_rows=50000):
    """Finite, exact local branch search. Any unknown/limited part retained.
    symbolic path and support path proposal only, never a formal diagnosis. Limits cannot enlarge raw budget.
    """
    from verify_r1.exact_feasibility import feasible
    caps=contract.budget
    for x in (max_nodes,max_depth):
        if x is not None:integer(x,1)
    if max_splits is not None:integer(max_splits)
    integer(feasibility_rows,1)
    max_nodes=min(caps.max_nodes,max_nodes if max_nodes is not None else caps.max_nodes)
    max_depth=min(caps.max_depth,max_depth if max_depth is not None else caps.max_depth)
    max_splits=min(caps.max_splits,max_splits if max_splits is not None else caps.max_splits)
    k=run_identity(contract,policy,mode)
    rt=root(contract,policy,mode)
    root_result=feasible(rt.region.support_constraints,tuple(s.id for s in rt.region.samples),max_rows=feasibility_rows)
    nodes={rt.region.id:rt};expansions=[];queue=[rt.region.id];splits=0
    if root_result.status!='FEASIBLE':
        nodes[rt.region.id]=frontier(rt,'ROOT_FEASIBILITY_'+root_result.status);queue=[]
    cpu=process_time();wall=monotonic()
    while queue:
        i=queue.pop(0);n=nodes[i]
        if n.phase not in ('OPEN','CHOOSE_CUTOFF','CHECK_RECORD_END'):continue
        if ((caps.cpu_seconds is not None and process_time()-cpu>=float(caps.cpu_seconds)) or
            (caps.wall_seconds is not None and monotonic()-wall>=float(caps.wall_seconds))):
            nodes[i]=frontier(n,'TIME_BUDGET');continue
        # terminal/cutoff branch may be valid without further firing at depth bound
        plans=branch_specs(contract,policy,n)
        if len(n.region.history)>=max_depth and any(b.action=='FIRE' for b in plans):
            nodes[i]=frontier(n,'DEPTH_BUDGET');continue
        # Cap work before expanding. Cannot omit hard-to-test branches.
        if len(nodes)+len(plans)>max_nodes or splits+max(0,len(plans)-1)>max_splits:
            nodes[i]=frontier(n,'NODE_OR_SPLIT_BUDGET');continue
        splits+=max(0,len(plans)-1)
        er=[];children=[]
        try:
            for b in plans:
                child=materialize(contract,policy,k,n,b)
                f=feasible(child.region.support_constraints,tuple(s.id for s in child.region.samples),max_rows=feasibility_rows)
                if f.status=='INFEASIBLE':
                    er.append(EdgeRecord(b,f.status,f,None));continue
                if f.status=='UNKNOWN':child=frontier(child,'FEASIBILITY_BUDGET')
                nodes[child.region.id]=child;children.append(child.region.id)
                er.append(EdgeRecord(b,f.status,f,child.region.id))
                if child.phase in ('OPEN','CHOOSE_CUTOFF','CHECK_RECORD_END'):queue.append(child.region.id)
        except Exception as exc:
            # Do not certify a partial expansion whose task semantics failed.
            for j in children:nodes.pop(j,None)
            queue=[j for j in queue if j not in children]
            nodes[i]=frontier(n,'SEMANTIC_ERROR:'+type(exc).__name__+':'+str(exc));continue
        if not children:
            nodes[i]=frontier(n,'NO_PROVABLE_CHILD');continue
        part=RegionPartition(i,tuple(children),contract.semantic_sha,evidence_sha(tuple(er)))
        expansions.append(Expansion(i,tuple(er),part,any(b.discrete_key.startswith('immediate:') for b in plans)))
    status='PARTIAL' if any(x.phase=='FRONTIER' for x in nodes.values()) else 'PROPOSED_EXHAUSTION'
    return Tree(contract,policy,k,mode,rt.region.id,tuple(nodes.values()),tuple(expansions),root_result,splits,max_nodes,max_depth,max_splits,feasibility_rows,status)
