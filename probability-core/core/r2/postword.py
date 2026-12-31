"""Versioned coarsening of a source-verified post-completion word/time map.

This is a separate source-policied query, NOT the fixed canonical mathematical contract time-only map
and NOT a complete continuous Q1 density. No canonical mathematical contract/symbolic path and support observation key mutated.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from core.contracts import (Class,ObservationUnit,UnitKind,Interval,Termination,evidence_sha,bridge_legacy)
from canonical_adapter import parse_raw
from verify_r1.tree_checker import verify_tree
from verify_r1.partition_checker import check_partition
from verify_r2.exact_mass import integrate_exact
from r2_evidence.historical_policy_audit.resolve_archive_policy import resolve
from .measure import _laws,_guard,_const

@dataclass(frozen=True)
class PostwordRow:
    region_id:str
    source_region_sha:str
    class_id:Class
    unit:ObservationUnit
    constraints:tuple
    weight:F
    proof:object
    mass:F

@dataclass(frozen=True)
class PostwordProjection:
    source_raw_sha:str
    input_sha256:str
    original_joint_key:str
    source_policy_ref:str
    source_joint_key:str
    coarsened_key:str
    width:F
    rows:tuple[PostwordRow,...]
    covers:tuple
    cells:tuple # (class,unit,exact joint mass)
    word_marginal:tuple # (class,postword,exact mass)
    q0:F
    q1:F
    scope:str='SOURCE_POLICY_BOUND_FINITE_COARSENING_NOT_CONTINUOUS_Q1'
    formal_solver_calls:int=0

def produce_postword(tree,raw,width=F(1),*,max_bins=128):
    if type(width) is not F or width<=0:raise ValueError('positive rational width')
    c=tree.contract
    if tree.mode!='MASS' or c!=bridge_legacy(parse_raw(raw)):raise ValueError('actual input binding')
    v=verify_tree(tree,semantic_sha=c.semantic_sha,expected_policy=tree.policy)
    if v.status!='PASS':raise ValueError('postword coarsening requires complete independent R1 tree')
    policy=resolve(raw)
    if policy.get('projection')!='POSTCOMPLETION_WORD_TIME_JOINT' or not policy['status'].startswith('SOURCE_POLICY_RECONSTRUCTED'):
        raise ValueError('source does not establish this map')
    p=tree.policy;cf=policy['policy']
    if (p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero)!=((),cf['completion_time_available'],cf['termination_observable'],cf['include_record_end_zero']):
        raise ValueError('tree scenario disagrees with archived policy')
    source_ref=policy['evidence_sha256']
    joint=evidence_sha(('r2-source-projection/postcompletion-word-time/v1',c.joint_key,source_ref))
    coarse=evidence_sha((joint,'finite_half_open',F(0),width))
    count=c.task.horizon//width+1
    if count>max_bins:raise ValueError('projection bins cap')
    rows=[];covers=[]
    for n in tree.leaves:
        r=n.region
        if n.phase!='TERMINAL' or r.termination is not Termination.COMPLETE or not n.record_complete or r.first_completion is None:
            raise ValueError('source-specific coarsening currently requires complete records; cannot discard other records')
        i=next(i for i,x in enumerate(r.history) if x.transition_id in c.task.completion_transitions)
        word=tuple(x.observed_label for x in r.history[i+1:] if x.observed_label is not None)
        vars=tuple(x.id for x in r.samples);laws=_laws(tree,r);gs=[]
        for k in range(count):
            lo=F(k)*width;hi=lo+width
            g=(_guard(_const(lo),'<=',r.first_completion,'source-bin-closed:'+str(k)),_guard(r.first_completion,'<',_const(hi),'source-bin-open:'+str(k)))
            gs.append(g);constraints=r.mass_constraints+g
            q=integrate_exact(vars,laws,constraints)
            if q.status!='EXACT':raise ValueError('coarsening needs qualified exact low-dimensional integral')
            rows.append(PostwordRow(r.id,evidence_sha(r),r.event_class,ObservationUnit(UnitKind.BIN,word=word,lo=lo,hi=hi),constraints,r.weight,q,q.mass*r.weight))
        proof=check_partition(r.mass_constraints,tuple(gs),vars,exclusive=True)
        if proof.status!='PASS':raise ValueError('source finite partition not verified')
        covers.append((r.id,proof))
    cells={};words={};qs={Class.H0:F(0),Class.H1:F(0)}
    for r in rows:
        k=(r.class_id,r.unit);cells[k]=cells.get(k,F(0))+r.mass
        k=(r.class_id,r.unit.word);words[k]=words.get(k,F(0))+r.mass
        qs[r.class_id]+=r.mass
    if sum(qs.values())!=1:raise ValueError('source coarsened joint mass does not sum to one')
    return PostwordProjection(c.source_raw_sha,c.semantic_sha,c.joint_key,source_ref,joint,coarse,width,tuple(rows),tuple(covers),
        tuple((i,u,v) for (i,u),v in sorted(cells.items(),key=lambda kv:repr(kv[0]))),
        tuple((i,w,v) for (i,w),v in sorted(words.items(),key=lambda kv:repr(kv[0]))),qs[Class.H0],qs[Class.H1])
