"""Independent symbolic replay and exact cover/partition qualification.

Imports only canonical mathematical contract immutable primitives and independent checker modules; no
candidate semantic generator or branch application. Duck-typed Tree transport
is compared to independently reconstructed rule payload. No risk or vP.
"""
from dataclasses import dataclass,replace
from fractions import Fraction as F
from itertools import combinations
from core.contracts import (CanonicalContract, Marking, Affine, Constraint, Clock, Sample,
 TraceStep, PathRegion, Termination, Class, TransitionKind, evidence_sha, RegionPartition)
from .exact_feasibility import verify_result, feasible
from .partition_checker import BranchSpec, check_partition
from .concrete_replay import verify_region_witness,ReplayPolicy as ConcretePolicy

class VerificationError(Exception):pass
def ck(b,msg):
    if not b:raise VerificationError(msg)
def aff(x):return Affine(F(x))
def add(a,b):
    keys=set(dict(a.terms))|set(dict(b.terms));d1=dict(a.terms);d2=dict(b.terms)
    z=tuple((k,d1.get(k,F(0))+d2.get(k,F(0))) for k in sorted(keys))
    return Affine(a.offset+b.offset,tuple((k,c) for k,c in z if c))
def sub(a,b):return add(a,Affine(-b.offset,tuple((k,-v) for k,v in b.terms)))
def lin(a,op,b,name):return Constraint(name,sub(a,b),op)
def evala(a,w):return a.offset+sum(v*w[k] for k,v in a.terms)
def mk(x):return Marking(tuple(sorted((p,v) for p,v in x.items() if v)))
def enabled(model,m):
    x=dict(m.counts)
    return {t.id:t for t in model.transitions if all(x.get(p,0)>=n for p,n in t.pre.counts)}
def variables(r):return tuple(s.id for s in r.samples)
def sig(c):return (c.affine,c.relation)
def same_constraints(a,b):return len(a)==len(b) and sorted((repr(sig(x)) for x in a))==sorted((repr(sig(x)) for x in b))
def mk_sample(t,step,time):
    # Reconstruct from source law and event ID, not claimed clock. 
    id='sample:'+step+':'+t.id
    x=Affine(F(0),((id,F(1)),))
    sample=Sample(id,t.id,step,evidence_sha(t.law),t.law.lo,t.law.hi)
    clock=Clock(t.id,id,time,add(time,x))
    constraints=(lin(aff(t.law.lo),'<=',x,'support-lo:'+id),)
    if t.law.hi is not None:constraints+=(lin(x,'<=',aff(t.law.hi),'support-hi:'+id),)
    return sample,clock,constraints

@dataclass(frozen=True)
class Rule:
    id:str; action:str; guards:tuple; category:str='continuous'; tid:str|None=None
    time:Affine|None=None; classification:Class|None=None; factor:F=F(1)
    term:Termination|None=None; cutoff:Affine|None=None; complete:bool=False
    zero:Constraint|None=None

def expected_rules(c,p,n):
    r=n.region;task=c.task
    def end(key,guard,term,when,complete=False):return Rule(key,'END',guard,time=when,term=term,complete=complete)
    if n.phase=='CHECK_RECORD_END':
        return (end('record-end-now',(lin(n.now,'==',n.cutoff,'record-end-now'),),Termination.COMPLETE,n.cutoff,n.record_complete),
                Rule('record-continue','CONTINUE',(lin(n.now,'<',n.cutoff,'record-before-end'),)))
    if n.phase=='CHOOSE_CUTOFF':
        end_at=add(r.first_completion,aff(task.B_d));ha=aff(task.horizon)
        return (Rule('cutoff-full','CUTOFF',(lin(end_at,'<=',ha,'bd-full'),),cutoff=end_at,complete=True),
                Rule('cutoff-truncated','CUTOFF',(lin(ha,'<',end_at,'bd-truncated'),),cutoff=ha))
    if r.first_completion is not None and task.B_d==0:return (end('first-completion',(),Termination.COMPLETE,n.now,True),)
    if r.first_completion is None and n.marking in p.legal_stop_markings:return (end('legal-stop',(),Termination.LEGAL_STOP,n.now),)
    e=enabled(c.model,n.marking)
    if not e:
        if r.first_completion is not None:return (end('completed-no-more-events',(),Termination.COMPLETE,n.cutoff,n.record_complete),)
        return (end('deadlock',(),Termination.DEADLOCK,n.now),)
    imm={i:t for i,t in e.items() if t.kind is TransitionKind.IMMEDIATE}
    def choices(t,when,guard,category,f):
        if t.id in task.fault_transitions and r.first_fault is None and r.first_completion is None:
            return (Rule('fire:'+evidence_sha((t.id,'H1')),'FIRE',guard+(lin(when,'<=',aff(task.H_psi),'fault-window-closed'),),category,t.id,when,Class.H1,f),
                    Rule('fire:'+evidence_sha((t.id,'H0')),'FIRE',guard+(lin(aff(task.H_psi),'<',when,'fault-after-window'),),category,t.id,when,Class.H0,f))
        return (Rule('fire:'+evidence_sha((t.id,None)),'FIRE',guard,category,t.id,when,None,f),)
    ans=[]
    if imm:
        total=sum((x.weight for x in imm.values()),F(0))
        for i,t in sorted(imm.items()):ans.extend(choices(t,n.now,(),'immediate:'+i,t.weight/total))
        return tuple(ans)
    clocks={cl.transition_id:cl for cl in r.active}
    ck(set(e)==set(clocks),'timed enabling mismatch')
    excluded=r.first_completion is not None and not p.include_record_end_zero
    after_deadline_cmp='<=' if excluded else '<'
    before_end_cmp='<' if excluded else '<='
    term=Termination.COMPLETE if r.first_completion is not None else Termination.HORIZON
    ans.append(end('horizon-before-next',tuple(lin(n.cutoff,after_deadline_cmp,clocks[i].deadline,'no-fire:'+i) for i in sorted(e)),term,n.cutoff,n.record_complete if term is Termination.COMPLETE else False))
    for i,t in sorted(e.items()):
        at=clocks[i].deadline
        g=(lin(n.now,'<=',at,'nonnegative-delay'),lin(at,before_end_cmp,n.cutoff,'before-record-end' if excluded else 'within-horizon'))
        g+=tuple(lin(at,'<=' if n.mode=='SUPPORT' else '<',clocks[j].deadline,('support-winner:' if n.mode=='SUPPORT' else 'unique-winner:')+j) for j in sorted(e) if j!=i)
        ans.extend(choices(t,at,g,'continuous',F(1)))
    if n.mode=='MASS':
        for width in range(2,len(e)+1):
            for tied in combinations(sorted(e),width):
                at=clocks[tied[0]].deadline
                gs=(lin(n.now,'<=',at,'tie-delay'),lin(at,before_end_cmp,n.cutoff,'tie-before-end' if excluded else 'tie-within-horizon'))
                equal=tuple(lin(clocks[j].deadline,'==',at,'tie-equal:'+j) for j in tied[1:])
                gs+=equal+tuple(lin(at,'<',clocks[j].deadline,'tie-other:'+j) for j in sorted(e) if j not in tied)
                ans.append(Rule('tie:'+evidence_sha(tied),'TIE_ZERO',gs,time=at,zero=next((x for x in equal if x.affine.terms),None)))
    return tuple(ans)

def match_rule(q,b):
    ck((b.key,b.action,b.discrete_key,b.tid,b.time,b.event_class,b.factor,b.termination,b.cutoff,b.record_complete,b.zero_eq)==
       (q.id,q.action,q.category,q.tid,q.time,q.classification,q.factor,q.term,q.cutoff,q.complete,q.zero),'edge action or semantic field differs')
    ck(same_constraints(q.guards,b.guard),'branch guard differs from independent model rules')

def expected_child(c,p,k,n,q):
    """Independently reconstruct exact parent restriction and fresh sample
    products. Returns expected PathRegion, control metadata, law extension."""
    r=n.region;rid=evidence_sha((k,r.id,q.id));base=r.support_constraints+q.guards
    cls=q.classification or r.event_class
    # use actual rule classification even Class.H0 is truthy
    z=replace(r,id=rid,parent_id=r.id,event_class=cls,support_constraints=base,mass_constraints=base,partition_ref=None)
    md=(n.marking,n.now,n.cutoff,'OPEN',n.mode,n.record_complete,None,None)
    if q.action=='END':
        z=replace(z,termination=q.term,event_class=Class.H0 if cls is Class.UNKNOWN else cls)
        return z,(n.marking,n.now,n.cutoff,'TERMINAL',n.mode,q.complete,q.time,None),(),()
    if q.action=='CUTOFF':
        return z,(n.marking,n.now,q.cutoff,'OPEN' if p.include_record_end_zero else 'CHECK_RECORD_END',n.mode,q.complete,None,None),(),()
    if q.action=='CONTINUE':return z,md,(),()
    if q.action=='TIE_ZERO':
        if q.zero is None:
            z=replace(z,termination=Termination.FRONTIER,frontier_reason='TIE_ZERO_UNPROVEN')
            return z,(n.marking,n.now,n.cutoff,'FRONTIER',n.mode,n.record_complete,None,None),(),()
        return z,(n.marking,n.now,n.cutoff,'TIE_ZERO',n.mode,n.record_complete,q.time,evidence_sha(q.zero)),(),()
    ck(q.action=='FIRE','nonfiring branch type')
    e=enabled(c.model,n.marking);tr=e[q.tid]
    # independent vector update: P -> consume -> produce
    m=dict(n.marking.counts);pre=dict(tr.pre.counts);post=dict(tr.post.counts)
    d={i:m.get(i,0)-pre.get(i,0) for i in c.model.places};ck(all(v>=0 for v in d.values()),'negative marking')
    mdmark=mk(d);final=mk({i:d[i]+post.get(i,0) for i in d})
    ck(all(v<=c.task.k_bound for _,v in final.counts),'actual k bound violated')
    ep=set(e)&set(enabled(c.model,mdmark))&set(enabled(c.model,final));ep.discard(tr.id)
    old={i.transition_id:i for i in r.active};updated=[];samples=[];support=[]
    step='step:'+str(len(r.history)+1)+':'+tr.id
    for i,t in sorted(enabled(c.model,final).items()):
        if t.kind is TransitionKind.IMMEDIATE:continue
        if i in ep:ck(i in old,'persistent sample missing');updated.append(old[i])
        else:
            sm,cl,g=mk_sample(t,step,q.time);samples.append(sm);updated.append(cl);support.extend(g)
    fault=r.first_fault
    done=r.first_completion
    if fault is None and done is None and tr.id in c.task.fault_transitions:fault=q.time
    phase='CHECK_RECORD_END' if done is not None and not p.include_record_end_zero else 'OPEN'
    if done is None:
        a=final in c.task.completion_markings;b=tr.id in c.task.completion_transitions
        ck(a==b,'completion task inconsistency')
        if a:
            done=q.time
            if cls is Class.UNKNOWN:cls=Class.H0
            if c.task.B_d>0:phase='CHOOSE_CUTOFF'
    trace=TraceStep(step,tr.id,n.marking,mdmark,final,q.time,r.active,tuple(updated),tr.label)
    base+=tuple(support)
    z=replace(z,history=r.history+(trace,),samples=r.samples+tuple(samples),active=tuple(updated),weight=r.weight*q.factor,
      support_constraints=base,mass_constraints=base,event_class=cls,first_fault=fault,first_completion=done)
    return z,(final,q.time,n.cutoff,phase,n.mode,n.record_complete,None,None),tuple(s.id for s in samples),tuple(support)

def same_node(n,r,meta,allow_frontier):
    m,now,cutoff,phase,mode,rec,end,zero=meta
    resume='OPEN' if phase=='FRONTIER' else None;proposed=None
    if allow_frontier and n.phase=='FRONTIER' and phase in ('OPEN','CHOOSE_CUTOFF','CHECK_RECORD_END','TERMINAL','TIE_ZERO'):
        # A computation may decline to certify even a proposed child. No
        # definitive physical terminal is then emitted.
        ck(n.region.termination is Termination.FRONTIER and n.region.frontier_reason not in (None,''),'frontier metadata')
        r=replace(r,termination=Termination.FRONTIER,frontier_reason=n.region.frontier_reason)
        resume=phase;proposed=end;phase='FRONTIER';end=None
    ck(n.region==r,'typed region differs from independent reconstruction')
    ck((n.marking,n.now,n.cutoff,n.phase,n.mode,n.record_complete,n.end_time,n.zero_face_ref)==(m,now,cutoff,phase,mode,rec,end,zero),'node monitor or phase differs')
    ck(n.resume_phase==resume and n.proposed_end_time==proposed,'frontier continuation identity differs')

@dataclass(frozen=True)
class TreeVerification:
    status:str
    reasons:tuple
    nodes:int
    edges:int
    partition_passes:int
    concrete_passes:int
    proof_payloads:tuple
    checked_terminal_ids:tuple

def verify_tree(tree,*,max_checks=10000,max_total_work=3000000,semantic_sha=None,expected_policy=None):
    """All root/tree/edge semantics and C2 geometric cover independently replay.
    PASS means the supplied scope is complete/consistent, PARTIAL on any frontier.
    Does not itself prove policy provenance or language domain membership.
    """
    count=edges=parts=replays=0;proofs=[];termids=[];undecided=False;unproved_nonfrontier=[]
    try:
        c=tree.contract;p=tree.policy
        ck(type(c) is CanonicalContract,'must supply real canonical input')
        if semantic_sha is not None:ck(c.semantic_sha==semantic_sha,'original input binding mismatch')
        if expected_policy is not None:ck(p==expected_policy,'policy binding mismatch')
        ck(tree.mode in ('SUPPORT','MASS'),'bad mode')
        ck(type(tree.node_limit) is int and 1<=tree.node_limit<=c.budget.max_nodes and type(tree.depth_limit) is int and 1<=tree.depth_limit<=c.budget.max_depth and type(tree.split_limit) is int and 0<=tree.split_limit<=c.budget.max_splits and type(tree.feasibility_rows) is int and tree.feasibility_rows>0,'raw budget exceeded or invalid')
        ck(type(tree.used_splits) is int and 0<=tree.used_splits<=tree.split_limit and len(tree.nodes)<=tree.node_limit and all(len(n.region.history)<=tree.depth_limit for n in tree.nodes),'actual expansion exceeds budget')
        ck(all(v<=c.task.k_bound for _,v in c.model.initial.counts),'initial marking violates k bound')
        k=evidence_sha(('r1-symbolic/v1',c.joint_key,p,tree.mode));ck(k==tree.run_key,'run identity')
        rid=evidence_sha((k,'root'));ck(tree.root_id==rid,'root identity')
        curr={n.region.id:n for n in tree.nodes};ck(len(curr)==len(tree.nodes) and rid in curr,'duplicate/missing node')
        ex={v.node_id:v for v in tree.expansions};ck(len(ex)==len(tree.expansions),'duplicate expansions')
        s=[];cl=[];g=[]
        for i,t in sorted(enabled(c.model,c.model.initial).items()):
            if t.kind is TransitionKind.TIMED:
                a,b,d=mk_sample(t,'initial',aff(0));s.append(a);cl.append(b);g.extend(d)
        rr=PathRegion(rid,None,c.semantic_sha,(),tuple(s),tuple(cl),F(1),tuple(g),tuple(g),None,Class.UNKNOWN,None,None,None,None)
        same_node(curr[rid],rr,(c.model.initial,aff(0),aff(c.task.horizon),'OPEN',tree.mode,False,None,None),True)
        vals={}
        if tree.root_feasible.status=='FEASIBLE':
            ck(verify_result(rr.support_constraints,tree.root_feasible,variables(rr)),'root feasibility certificate');vals[rid]=tree.root_feasible.witness
        else:
            ck(curr[rid].phase=='FRONTIER','unknown root must be frontier');undecided=True
        pending=[rid];seen=set()
        cp=ConcretePolicy(p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero)
        while pending:
            i=pending.pop();ck(i not in seen,'repeated graph node/cycle');seen.add(i);count+=1;n=curr[i];r=n.region
            ck(r.input_sha256==c.semantic_sha and r.mass_constraints==r.support_constraints,'region input/typed domain identity')
            if n.phase=='FRONTIER':
                ck(i not in ex and r.termination is Termination.FRONTIER and n.resume_phase in ('OPEN','CHOOSE_CUTOFF','CHECK_RECORD_END','TERMINAL','TIE_ZERO'),'frontier cannot claim expansion or omit resume state')
                ck(not r.frontier_reason.startswith('SEMANTIC_ERROR:'),'subject semantic error: '+r.frontier_reason)
                if r.frontier_reason=='DEPTH_BUDGET':ck(len(r.history)>=tree.depth_limit,'fake depth limit')
                if r.frontier_reason=='NODE_OR_SPLIT_BUDGET':
                    nr=replace(r,termination=None,frontier_reason=None);nrn=replace(n,region=nr,phase=n.resume_phase,resume_phase=None,proposed_end_time=None)
                    ps=expected_rules(c,p,nrn);ck(len(tree.nodes)+len(ps)>tree.node_limit or tree.used_splits+max(0,len(ps)-1)>tree.split_limit,'false node/split limit')
                undecided=True;continue
            if n.phase in ('TERMINAL','TIE_ZERO'):
                ck(i not in ex and i in vals,'leaf needs feasibility witness and no expansion')
                if n.phase=='TERMINAL':
                    verify_region_witness(c,r,vals[i],policy=cp,end_time=evala(n.end_time,vals[i]),mass=(tree.mode=='MASS'))
                    replays+=1;termids.append(i)
                else:ck(n.zero_face_ref is not None and r.termination is None,'tie lacks distinct zero-measure proof')
                continue
            ck(n.phase in ('OPEN','CHOOSE_CUTOFF','CHECK_RECORD_END') and i in ex,'missing full local expansion')
            # Domain invariant: now and all active clocks are ordered. All
            # times are affine in original samples. A violating witness rejects.
            checks=[lin(n.cutoff,'<',n.now,'bad-cutoff')]
            checks.extend(lin(cl.deadline,'<',n.now,'overdue') for cl in r.active)
            for b in checks:
                f=feasible(r.support_constraints+(b,),variables(r))
                ck(f.status!='FEASIBLE','overdue or over-cutoff state')
                if f.status=='UNKNOWN':undecided=True;unproved_nonfrontier.append('UNPROVEN_CLOCK_INVARIANT:'+i)
                else:ck(verify_result(r.support_constraints+(b,),f,variables(r)),'invariant certificate')
            rules={q.id:q for q in expected_rules(c,p,n)}
            e=ex[i];claimed={v.branch.key:v for v in e.edges}
            ck(len(claimed)==len(e.edges) and set(rules)==set(claimed),'missing or extra semantic branch')
            groups=tuple(sorted(set(q.category for q in rules.values())))
            discrete=any(x.startswith('immediate:') for x in groups)
            ck(e.discrete==discrete,'discrete choice marker differs')
            if discrete:
                factors={q.category:q.factor for q in rules.values()};ck(sum(factors.values(),F(0))==1,'immediate weights do not conserve')
            bs=[];kids=[]
            for er in e.edges:
                q=rules[er.branch.key];match_rule(q,er.branch);edges+=1
                exp,meta,new,extension=expected_child(c,p,k,n,q)
                vc=variables(exp);ck(er.outcome==er.feasibility.status,'edge feasibility status mismatch')
                # Candidate constraints are compared independently (exact names
                # are deterministic in transport); C2 proves set relations.
                if er.outcome=='INFEASIBLE':
                    ck(er.child_id is None and verify_result(exp.support_constraints,er.feasibility,vc),'unproved empty child')
                else:
                    ck(er.child_id==exp.id and exp.id in curr,'missing expected child')
                    same_node(curr[exp.id],exp,meta,True)
                    if er.outcome=='FEASIBLE':
                        ck(verify_result(exp.support_constraints,er.feasibility,vc),'child feasibility certificate')
                        vals[exp.id]=er.feasibility.witness
                    else:ck(curr[exp.id].phase=='FRONTIER','unproved child must remain frontier');undecided=True
                    kids.append(exp.id);pending.append(exp.id)
                bs.append(BranchSpec(q.id,q.guards,q.category,new,extension,exp.support_constraints))
            ck(e.partition is not None and e.partition==RegionPartition(i,tuple(kids),c.semantic_sha,evidence_sha(e.edges)),'partition proof/ref binding')
            partition=check_partition(r.support_constraints,tuple(bs),variables(r),exclusive=(tree.mode=='MASS' or discrete),
             expected_categories=groups,max_checks=max_checks,max_total_work=max_total_work)
            proofs.append((i,partition));ck(partition.status!='FAIL','independent C2 set failure:'+partition.reason)
            if partition.status=='PASS':parts+=1
            else:undecided=True;unproved_nonfrontier.append('UNPROVEN_C2:'+i)
        ck(seen==set(curr) and set(ex)<=seen,'dangling/forged node or proof')
        ck(tree.used_splits==sum(max(0,len(x.edges)-1) for x in ex.values()) or undecided,'split counter mismatch')
        ck(tree.status==('PARTIAL' if any(n.phase=='FRONTIER' for n in curr.values()) else 'PROPOSED_EXHAUSTION'),'tree scope label differs')
        return TreeVerification('PARTIAL' if undecided else 'PASS',tuple(unproved_nonfrontier),count,edges,parts,replays,tuple(proofs),tuple(termids))
    except Exception as exc:
        return TreeVerification('FAIL',(type(exc).__name__+':'+str(exc),),count,edges,parts,replays,tuple(proofs),tuple(termids))
