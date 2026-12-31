"""Independent source-policy and region-map reconstruction.

Does not call projection producer. Every timing assertion is tested against
the entire closed symbolic path and support support, not just an example firing assignment.
"""
from fractions import Fraction as F
from core.contracts import evidence_sha,bridge_legacy,Termination,Class,TimePrecision,Affine,Constraint
from canonical_adapter import parse_raw
from verify_r1.tree_checker import verify_tree
from verify_r1.exact_feasibility import feasible
from r2_evidence.historical_policy_audit.resolve_archive_policy import resolve
from core.r3.source_postword_types import SourceProjection,SourceProjectionRow

def _sub(a,b):
    terms=dict(a.terms)
    for k,v in b.terms:terms[k]=terms.get(k,F(0))-v
    return Affine(a.offset-b.offset,tuple(sorted((k,v) for k,v in terms.items() if v)))

def _proved_le(a,b,r,tag):
    # To establish a <= b, ensure b < a has no feasible solution.
    witness=Constraint(tag,_sub(b,a),'<')
    return feasible(r.support_constraints+(witness,),tuple(s.id for s in r.samples)).status=='INFEASIBLE'

def verify_source_projection(tree,raw,candidate):
    try:
        if type(candidate) is not SourceProjection or candidate.scope!='SOURCE_POLICY_BOUND_CONTINUOUS_PROJECTION_MAP_ONLY' or candidate.formal_solver_calls!=0:return False
        c=bridge_legacy(parse_raw(raw))
        if c!=tree.contract or tree.mode!='MASS' or c.observation.precision is not TimePrecision.EXACT:return False
        tv=verify_tree(tree,semantic_sha=c.semantic_sha,expected_policy=tree.policy)
        if tv.status=='FAIL' or tv.reasons or tv.partition_passes!=len(tree.expansions):return False
        archived=resolve(raw)
        if archived.get('status')!='SOURCE_POLICY_RECONSTRUCTED_PENDING_R1_R2_RECHECK' or archived.get('projection')!='POSTCOMPLETION_WORD_TIME_JOINT':return False
        if archived['raw_sha256']!=c.source_raw_sha:return False
        p=tree.policy; pol=archived['policy'];ref=archived['evidence_sha256']
        if (p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero)!=(tuple(pol['legal_stop_markings']),True,False,True):return False
        if (pol['completion_time_available'],pol['termination_observable'],pol['include_record_end_zero'])!=(True,False,True):return False
        joint=evidence_sha(('r2-source-projection/postcompletion-word-time/v1',c.joint_key,ref))
        if (candidate.source_raw_sha,candidate.input_sha256,candidate.original_joint_key,candidate.source_policy_ref,candidate.source_joint_key,candidate.r1_run_key,candidate.r1_tree_sha256)!=(c.source_raw_sha,c.semantic_sha,c.joint_key,ref,joint,tree.run_key,evidence_sha(tree)):return False
        leaves=tree.leaves
        if len(candidate.rows)!=len(leaves):return False
        tr={a.id:a for a in c.model.transitions};mc=set(c.task.completion_markings)
        expected_complete=tv.status=='PASS';seen=set()
        for n,row in zip(leaves,candidate.rows):
            r=n.region
            if type(row) is not SourceProjectionRow or row.region_id in seen or (row.region_id,row.source_region_sha,row.class_id)!=(r.id,evidence_sha(r),r.event_class):return False
            seen.add(row.region_id)
            kind='UNRESOLVED'; fc=None; word=None; stepid=None;post=()
            if n.phase=='TIE_ZERO':kind='TIE_ZERO'
            elif n.phase=='FRONTIER':expected_complete=False
            elif n.phase=='TERMINAL':
                entries=[k for k,s in enumerate(r.history) if s.before not in mc and s.after in mc]
                if r.first_completion is None:
                    if entries or r.termination is Termination.COMPLETE:return False
                    kind='MISSING_TIME'
                else:
                    if not entries or r.termination is not Termination.COMPLETE:return False
                    k=entries[0]; s=r.history[k]
                    if s.transition_id not in c.task.completion_transitions or s.firing_time!=r.first_completion:return False
                    if any(v.transition_id in c.task.completion_transitions for v in r.history[:k]):return False
                    if not n.record_complete:expected_complete=False
                    else:
                        fc=s.firing_time;stepid=s.id; kind='AFFINE_TIME_WORD'
                        end=Affine(fc.offset+c.task.B_d,fc.terms); horizon=Affine(c.task.horizon)
                        # A complete closed record must not have an overrun of the specified full window.
                        if not _proved_le(end,horizon,r,'independent-full-record'):return False
                        post_steps=r.history[k+1:];post=tuple(v.id for v in post_steps)
                        visible=[]
                        for v in post_steps:
                            label=tr[v.transition_id].label
                            if label!=v.observed_label:return False
                            if label is not None:visible.append(label)
                            for a,b,tag in [(fc,v.firing_time,'post-after-completion'),(v.firing_time,end,'post-before-window-end'),(v.firing_time,horizon,'post-before-horizon')]:
                                if not _proved_le(a,b,r,tag):return False
                        word=tuple(visible)
            else:return False
            if (row.kind,row.first_completion,row.word,row.completion_step_id,row.post_steps)!=(kind,fc,word,stepid,post):return False
        return candidate.complete==expected_complete
    except Exception:return False
