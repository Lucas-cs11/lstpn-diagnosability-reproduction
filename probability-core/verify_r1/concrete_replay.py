"""Independent concrete replay of a canonical LSTPN witness.

Uses only immutable canonical mathematical contract contracts and exact rationals. It never enumerates
symbolic regions or calls the candidate transition generator. A concrete
verified prefix/witness is NOT a proof of path-space coverage.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from typing import Optional
from core.contracts import (CanonicalContract, Marking, TransitionKind, Class,
    Termination, ObsDimension, TimePrecision, PathRegion, Affine, rat, evidence_sha)

class ReplayError(ValueError):
    pass

def check(b,msg):
    if not b: raise ReplayError(msg)

def exact(x):
    try:return rat(x)
    except Exception as exc:raise ReplayError("exact rational required") from exc

@dataclass(frozen=True)
class ReplayPolicy:
    # Explicitly supplied evidence-linked resolution of policies not encoded
    # in the legacy canonical mathematical contract input. Empty legal_stop_markings is DIFFERENT from None.
    legal_stop_markings:Optional[tuple[Marking,...]]=None
    completion_time_available:Optional[bool]=None
    termination_observable:Optional[bool]=None
    include_record_end_zero:Optional[bool]=None
    # Label projection is the canonical map. We intentionally do not assume
    # that a post-fault internal terminal condition is externally observed.
    def __post_init__(self):
        if self.legal_stop_markings is not None:
            check(type(self.legal_stop_markings) is tuple and
                  all(type(x) is Marking for x in self.legal_stop_markings),"invalid legal stop policy")
        for v in (self.completion_time_available,self.termination_observable,self.include_record_end_zero):
            check(v is None or type(v) is bool,"policy flags require bool or None")

@dataclass(frozen=True)
class ConcreteClock:
    tid:str
    activation_step:int
    enabled_at:F
    sampled_delay:F
    @property
    def deadline(self):return self.enabled_at+self.sampled_delay

@dataclass(frozen=True)
class ReplayStep:
    step:int
    tid:str
    time:F
    before:Marking
    mid:Marking
    after:Marking
    clocks_before:tuple[ConcreteClock,...]
    clocks_after:tuple[ConcreteClock,...]
    observed_label:Optional[str]
    immediate_factor:F
    tie:tuple[str,...]

@dataclass(frozen=True)
class ReplayResult:
    steps:tuple[ReplayStep,...]
    samples:tuple[ConcreteClock,...]
    active:tuple[ConcreteClock,...]
    first_fault:Optional[F]
    first_completion:Optional[F]
    event_class:Class
    marking:Marking
    elapsed:F
    termination:Optional[Termination]
    weight:F
    word:tuple[str,...]
    observation:Optional[tuple]
    physical_violation:Optional[bool]
    pending:tuple[str,...]
    status:str


def _mark(d):return Marking(tuple(sorted((p,n) for p,n in d.items() if n>0)))
def _counts(m):return dict(m.counts)

def replay(contract, sequence, samples, *, policy=None, end_time=None, claimed_termination=None):
    """Verify a concrete run, with exact (activation_step,tid)->delay values.

    Initial activation uses step 0; post-firing activations use 1-based step
    number. All actual draws must be supplied, including disabled/unfired
    samples. No unused supplied draw is accepted. Timed simultaneous
    support-edge choices are legal, but their tie is explicitly recorded;
    this routine does NOT certify tie probability or density.
    If no external policy is provided, an otherwise legal local prefix is
    returned as PARTIAL_LOCAL_REPLAY, and unknown observation/termination
    semantics are retained. No domain/exhaustion assertion is made.
    """
    check(type(contract) is CanonicalContract,"must consume frozen R0 CanonicalContract")
    check(type(samples) is dict,"sample assignment must be a map")
    check(policy is None or type(policy) is ReplayPolicy,"unsupported policy type")
    policy=policy or ReplayPolicy()
    task=contract.task; model=contract.model; obs=contract.observation
    trans={t.id:t for t in model.transitions}
    timed={t.id for t in model.transitions if t.kind is TransitionKind.TIMED}
    immids=set(trans)-timed
    known=set(model.places)
    if policy.legal_stop_markings is not None:
        for m in policy.legal_stop_markings:
            check(set(_counts(m))<=known,"terminal marking references unknown place")
    assignments={}
    for key,v in samples.items():
        check(type(key) is tuple and len(key)==2 and type(key[0]) is int and key[0]>=0 and key[1] in timed,"invalid activation-key assignment")
        assignments[key]=exact(v)
    used=set(); draws=[]; steps=[]; word=[]; faults=None; completion=None
    weight=F(1); theta=F(0); marking=model.initial
    pending=set(contract.pending_semantic_obligations)
    if policy.legal_stop_markings is not None:pending.discard('LEGAL_TERMINATION_POLICY_UNSPECIFIED')
    if policy.termination_observable is not None:pending.discard('EXTERNAL_TERMINATION_OBSERVATION_UNSPECIFIED')
    if ObsDimension.TIME in obs.dimensions and policy.completion_time_available is None:
        pending.add('EXTERNAL_COMPLETION_TIME_UNSPECIFIED')
    if task.B_d>0 and policy.include_record_end_zero is None:
        pending.add('POST_COMPLETION_ENDPOINT_POLICY_UNSPECIFIED')
    def enabled(m):
        d=_counts(m)
        return {t.id for t in trans.values() if all(d.get(p,0)>=n for p,n in t.pre.counts)}
    def bound(m):
        check(all(n<=task.k_bound for _,n in m.counts),"actual marking violates k bound")
    def new_clock(tid,i,at):
        k=(i,tid)
        check(k in assignments,f"missing independent sample for activation {k}")
        check(k not in used,f"sample assignment reused {k}")
        law=trans[tid].law; x=assignments[k]
        check(law.lo<=x and (law.hi is None or x<=law.hi),f"sample outside support {k}")
        c=ConcreteClock(tid,i,at,x);used.add(k);draws.append(c);return c
    def tuples(a):return tuple(a[t] for t in sorted(a))
    def stoptag(m):return policy.legal_stop_markings is not None and m in policy.legal_stop_markings
    bound(marking)
    active={i:new_clock(i,0,theta) for i in sorted(enabled(marking)&timed)}
    for index,event in enumerate(sequence,1):
        check(type(event) in (tuple,list) and len(event)==2,"event must be (transition, absolute time)")
        tid,t=event;t=exact(t)
        check(tid in trans,"unknown transition"); tr=trans[tid]
        check(theta<=t<=task.horizon,"time reversal or beyond physical horizon")
        if completion is None:check(not stoptag(marking),"event after explicit non-completion legal stop")
        if completion is not None:
            stop=min(completion+task.B_d,task.horizon)
            check(task.B_d>0 and t<=stop,"event beyond first-completion observation window")
            if t==stop:
                check(policy.include_record_end_zero is True,
                      "post-completion endpoint event requires explicit inclusive policy")
        e=enabled(marking);actual_timed=e&timed;ie=e&immids
        check(set(active)==actual_timed,"active sample set inconsistent with marking")
        check(tid in e,"transition is not enabled")
        old=tuples(active); factor=F(1);tie=()
        if ie:
            check(tid in ie and t==theta,"immediate priority prohibits selected event or positive time")
            factor=tr.weight/sum(trans[i].weight for i in ie)
        else:
            check(tid in actual_timed and active[tid].deadline==t,"timed event must occur at its sampled deadline")
            check(all(c.deadline>=t for c in active.values()),"another active deadline precedes chosen event")
            tie=tuple(i for i in sorted(active) if active[i].deadline==t)
            if len(tie)==1:tie=()
        # At an immediate step, any already overdue timer is impossible too.
        check(all(c.deadline>=t for c in active.values()),"overdue active timer")
        d=_counts(marking)
        for p,n in tr.pre.counts:d[p]-=n
        mid=_mark(d);after_d=dict(d)
        for p,n in tr.post.counts:after_d[p]=after_d.get(p,0)+n
        after=_mark(after_d);bound(after)
        if completion is None:
            entered=after in task.completion_markings
            declared=tid in task.completion_transitions
            check(entered==declared,"completion marking and specified completion transition inconsistent")
            if faults is None and tid in task.fault_transitions:faults=t
            if entered:completion=t
        # no fault or completion updates after the actual first completion.
        persist=(e & enabled(mid) & enabled(after) & timed)-{tid}
        active={j:active[j] for j in sorted(persist)}
        for j in sorted((enabled(after)&timed)-persist):
            active[j]=new_clock(j,index,t)
        if tr.label is not None:word.append(tr.label)
        steps.append(ReplayStep(index,tid,t,marking,mid,after,old,tuples(active),tr.label,factor,tie))
        theta=t;marking=after;weight*=factor
    # Final endpoint: a missing end_time is just the current prefix timestamp;
    # physical deadlock/complete may be identifiable, not universal exhaustion.
    end=theta if end_time is None else exact(end_time)
    check(theta<=end<=task.horizon,"invalid end time")
    capture_end=task.horizon if completion is None else min(completion+task.B_d,task.horizon)
    check(end<=capture_end,"end beyond capture window")
    e=enabled(marking); ie=e&immids
    check(set(active)==e&timed,"terminal active clocks inconsistent")
    if completion is None and stoptag(marking):
        check(end==theta,"time continued after explicit legal stop")
    elif completion is None and not e:
        check(end==theta,"time continued after deadlock")
    elif completion is None or task.B_d>0:
        if end>theta:
            check(not ie,"positive quiet wait while immediate event enabled")
            check(all(c.deadline>=end for c in active.values()),"end skips mandatory timed firing")
    inferred=None
    # A terminal supported only under explicit no-stop policy is not inferred
    # for the actual legacy request with that obligation unknown.
    if completion is not None and task.B_d==0:
        check(end==completion,"Bd0 must stop at first completion");inferred=Termination.COMPLETE
    elif completion is not None and end==capture_end:
        endpoint_enabled=bool(ie or any(c.deadline==end for c in active.values()))
        if endpoint_enabled and policy.include_record_end_zero is not False:
            # Inclusion unknown or true: need execute the endpoint closure.
            pending.add('OBSERVATION_ENDPOINT_CLOSURE_UNPROVEN')
        else:inferred=Termination.COMPLETE
    elif completion is None and stoptag(marking):
        inferred=Termination.LEGAL_STOP
    elif not e and completion is None:
        if policy.legal_stop_markings is not None:inferred=Termination.DEADLOCK
        else:pending.add('DEADLOCK_VS_LEGAL_STOP_UNSPECIFIED')
    elif end==task.horizon:
        # H_A right end includes all legal zero-time behavior; mandatory
        # immediate or sampled deadline at H_A requires further execution.
        if ie or any(c.deadline==end for c in active.values()):
            pending.add('HORIZON_ENDPOINT_CLOSURE_UNPROVEN')
        elif policy.legal_stop_markings is not None:inferred=Termination.HORIZON
    if claimed_termination is not None:
        try:claim=Termination(claimed_termination)
        except Exception as exc:raise ReplayError("unknown claimed termination") from exc
        if claim is Termination.FRONTIER:
            check(inferred is None,"frontier mislabels established physical termination")
        else:check(inferred==claim,"claimed physical termination not proven by replay")
    if faults is not None:cl=Class.H1 if faults<=task.H_psi else Class.H0
    elif completion is not None or inferred in (Termination.LEGAL_STOP,Termination.DEADLOCK,Termination.HORIZON) or end>task.H_psi:cl=Class.H0
    else:cl=Class.UNKNOWN
    violation=None
    if cl is Class.H1:
        if completion is not None:violation=completion-faults>task.B_c
        elif inferred in (Termination.LEGAL_STOP,Termination.DEADLOCK,Termination.HORIZON) or end-faults>task.B_c:violation=True
    elif cl is Class.H0:violation=False
    # Never substitute internal z labels for the external observation policy.
    observation=None
    # Incomplete Bd capture is deliberately not exported as a full observation.
    record_full=(completion is None or end==completion+task.B_d)
    if inferred is not None and record_full and policy.termination_observable is False and (ObsDimension.TIME not in obs.dimensions or policy.completion_time_available is not None):
        parts=[]
        if ObsDimension.WORD in obs.dimensions:parts.append(('word',tuple(word)))
        if ObsDimension.TIME in obs.dimensions:
            value=completion if policy.completion_time_available else None
            if value is not None and obs.precision is TimePrecision.QUANTIZED:
                value=obs.origin+((value-obs.origin)//obs.width)*obs.width
            parts.append(('time',value))
        observation=tuple(parts)
    elif policy.termination_observable is True:
        pending.add('EXTERNAL_TERMINATION_VALUE_MAP_UNSPECIFIED')
    check(set(assignments)==used,"unused sample assignment (or fabricated future draw)")
    return ReplayResult(tuple(steps),tuple(draws),tuples(active),faults,completion,cl,marking,end,inferred,weight,tuple(word),observation,violation,tuple(sorted(pending)),
                        'VERIFIED_CONCRETE_LOCAL' if not pending else 'PARTIAL_LOCAL_REPLAY')


def _eval(expr,values):
    check(type(expr) is Affine,"not an R0 Affine")
    check(expr.variables<=set(values),"affine variable assignment missing")
    return expr.offset+sum(c*values[name] for name,c in expr.terms)


def verify_region_witness(contract,region,valuation,*,policy=None,end_time=None,mass=False):
    """Check a supplied canonical mathematical contract symbolic region's concrete point, not its coverage.

    Infers activation indexes from claimed clock appearance. Independently
    verifies those claims (clock identity, enable times, deadlines, law,
    support, step markings, weight, class etc.) against replay. Both support
    and mass constraints can be checked; never equates one point with C2.
    """
    check(type(region) is PathRegion,"must supply R0 PathRegion")
    check(region.input_sha256==contract.semantic_sha,"region/input semantic hash mismatch")
    check(type(valuation) is dict,"valuation map required");vals={k:exact(v) for k,v in valuation.items()}
    sby={s.id:s for s in region.samples}
    check(set(vals)==set(sby),"all original sample values must be assigned exactly")
    tr={t.id:t for t in contract.model.transitions}
    for sample in region.samples:
        check(sample.transition_id in tr and tr[sample.transition_id].kind is TransitionKind.TIMED,"sample law transition invalid")
        law=tr[sample.transition_id].law
        check(sample.support_lo==law.lo and sample.support_hi==law.hi and sample.law_sha256==evidence_sha(law),"sample law digest or support invalid")
    for c in region.support_constraints+(region.mass_constraints if mass else ()):
        v=_eval(c.affine,vals)
        check((v<=0 if c.relation=='<=' else v<0 if c.relation=='<' else v==0),f"constraint false: {c.name}")
    first_seen={}; initial_clocks=region.history[0].clocks_before if region.history else region.active
    def register(clocks,index):
        for clock in clocks:
            if clock.sample_id not in first_seen:first_seen[clock.sample_id]=(index,clock.transition_id)
    register(initial_clocks,0)
    for index,s in enumerate(region.history,1):register(s.clocks_after,index)
    check(set(first_seen)==set(sby),"sample without corresponding clock activation")
    step_ids=[s.id for s in region.history]
    for sid,(index,tid) in first_seen.items():
        # Initial activation ID is not standardized in canonical mathematical contract; validate every
        # noninitial sample against its concrete assigning step's ID.
        sample=sby[sid]
        check(sample.transition_id==tid,"sample transition changed")
        if index>0:check(sample.enable_event_id==step_ids[index-1],"sample enabling event doesn't match activating step")
    assignment={k:vals[sid] for sid,k in first_seen.items()}
    check(len(assignment)==len(sby),"duplicate sample activation")
    sequence=tuple((s.transition_id,_eval(s.firing_time,vals)) for s in region.history)
    result=replay(contract,sequence,assignment,policy=policy,end_time=end_time,claimed_termination=region.termination)
    def compare_clocks(given,truth):
        check(len(given)==len(truth),"active clocks missing or extra")
        a={c.transition_id:(first_seen[c.sample_id],_eval(c.enable_time,vals),_eval(c.deadline,vals)) for c in given}
        b={c.tid:((c.activation_step,c.tid),c.enabled_at,c.deadline) for c in truth}
        check(a==b,"clock sample identity, persistence, enable time or deadline mismatch")
    for s,t in zip(region.history,result.steps):
        check((s.before,s.mid,s.after,s.observed_label)==(t.before,t.mid,t.after,t.observed_label),"trace marking or observable label mismatch")
        compare_clocks(s.clocks_before,t.clocks_before);compare_clocks(s.clocks_after,t.clocks_after)
    compare_clocks(region.active,result.active)
    check(region.weight==result.weight,"incorrect immediate event weight")
    check((None if region.first_fault is None else _eval(region.first_fault,vals))==result.first_fault,"first designated fault mismatch")
    check((None if region.first_completion is None else _eval(region.first_completion,vals))==result.first_completion,"first completion mismatch")
    if region.event_class is not Class.UNKNOWN:check(region.event_class is result.event_class,"hypothesis changed")
    elif region.termination is not None and region.termination is not Termination.FRONTIER:
        check(result.event_class is Class.UNKNOWN,"physical terminal region lacks established hypothesis")
    if mass:
        check(all(not s.tie for s in result.steps),"concrete mass witness lies on a support tie")
    return result
