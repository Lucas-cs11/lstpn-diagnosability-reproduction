"""Independent source-map coarsening checker; no producer functions invoked."""
from fractions import Fraction as F
from core.contracts import (Class,Termination,ObservationUnit,UnitKind,Constraint,Affine,evidence_sha,bridge_legacy)
from canonical_adapter import parse_raw
from verify_r1.tree_checker import verify_tree
from verify_r1.partition_checker import check_partition,validate_checks
from .exact_mass import verify_exact
from r2_evidence.historical_policy_audit.resolve_archive_policy import resolve

def verify_postword(tree,raw,result):
    try:
        c=tree.contract;w=result.width
        if tree.mode!='MASS' or c!=bridge_legacy(parse_raw(raw)) or type(w) is not F or w<=0:return False
        v=verify_tree(tree,semantic_sha=c.semantic_sha,expected_policy=tree.policy)
        if v.status!='PASS':return False
        rs=resolve(raw)
        if rs.get('projection')!='POSTCOMPLETION_WORD_TIME_JOINT' or not rs['status'].startswith('SOURCE_POLICY_RECONSTRUCTED'):return False
        p=tree.policy
        if (p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero)!=((),True,False,True):return False
        ref=rs['evidence_sha256'];joint=evidence_sha(('r2-source-projection/postcompletion-word-time/v1',c.joint_key,ref))
        if (result.source_raw_sha,result.input_sha256,result.original_joint_key,result.source_policy_ref,result.source_joint_key,result.coarsened_key)!=(c.source_raw_sha,c.semantic_sha,c.joint_key,ref,joint,evidence_sha((joint,'finite_half_open',F(0),w))):return False
        if result.scope!='SOURCE_POLICY_BOUND_FINITE_COARSENING_NOT_CONTINUOUS_Q1' or result.formal_solver_calls!=0:return False
        expected=[];covers=[];cells={};words={};q={Class.H0:F(0),Class.H1:F(0)}
        ti={t.id:t for t in c.model.transitions}
        count=c.task.horizon//w+1
        if count>128:return False
        for n in tree.leaves:
            r=n.region
            if n.phase!='TERMINAL' or r.termination is not Termination.COMPLETE or not n.record_complete or r.first_completion is None:return False
            index=next(j for j,s in enumerate(r.history) if s.after in c.task.completion_markings)
            if r.history[index].transition_id not in c.task.completion_transitions or r.history[index].firing_time!=r.first_completion:return False
            word=tuple(s.observed_label for s in r.history[index+1:] if s.observed_label is not None)
            vs=tuple(s.id for s in r.samples);ls=tuple(ti[s.transition_id].law for s in r.samples);gs=[]
            for i in range(count):
                lo=w*i;hi=w*(i+1);a=r.first_completion
                guard=(Constraint('source-bin-closed:'+str(i),Affine(lo-a.offset,tuple((k,-v) for k,v in a.terms)),'<='),
                       Constraint('source-bin-open:'+str(i),Affine(a.offset-hi,a.terms),'<'))
                gs.append(guard)
                expected.append((r,word,lo,hi,vs,ls,r.mass_constraints+guard))
            proof=check_partition(r.mass_constraints,tuple(gs),vs,exclusive=True)
            if proof.status!='PASS' or not validate_checks(proof):return False
            covers.append((r.id,proof))
        if tuple(covers)!=result.covers or len(expected)!=len(result.rows):return False
        for (r,word,lo,hi,vs,ls,g),x in zip(expected,result.rows):
            unit=ObservationUnit(UnitKind.BIN,word=word,lo=lo,hi=hi)
            if (x.region_id,x.source_region_sha,x.class_id,x.unit,x.constraints,x.weight)!=(r.id,evidence_sha(r),r.event_class,unit,g,r.weight):return False
            if x.proof.status!='EXACT' or not verify_exact(vs,ls,g,x.proof) or x.mass!=x.proof.mass*r.weight:return False
            k=(r.event_class,unit);cells[k]=cells.get(k,F(0))+x.mass
            k=(r.event_class,word);words[k]=words.get(k,F(0))+x.mass;q[r.event_class]+=x.mass
        return (result.cells==tuple((i,u,v) for (i,u),v in sorted(cells.items(),key=lambda kv:repr(kv[0]))) and
                result.word_marginal==tuple((i,w,v) for (i,w),v in sorted(words.items(),key=lambda kv:repr(kv[0]))) and
                (result.q0,result.q1)==(q[Class.H0],q[Class.H1]) and sum(q.values())==1)
    except Exception:return False
